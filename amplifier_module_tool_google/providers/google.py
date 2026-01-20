"""Google Workspace collaboration provider."""

import base64
import os
from dataclasses import dataclass, field
from email.mime.text import MIMEText

import httpx
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
import io

from amplifier_module_tool_collab_core import (
    Channel,
    CollaborationProvider,
    Document,
    Message,
    Task,
    User,
)


# Scopes required for Google Workspace APIs
SCOPES = [
    # Admin SDK - Directory (users)
    "https://www.googleapis.com/auth/admin.directory.user.readonly",
    # Google Chat
    "https://www.googleapis.com/auth/chat.spaces.readonly",
    "https://www.googleapis.com/auth/chat.messages",
    "https://www.googleapis.com/auth/chat.messages.create",
    # Google Drive
    "https://www.googleapis.com/auth/drive",
    # Gmail
    "https://www.googleapis.com/auth/gmail.send",
    # Tasks
    "https://www.googleapis.com/auth/tasks",
]


@dataclass
class GoogleConfig:
    """Google Workspace configuration."""

    service_account_file: str | None = None
    service_account_info: dict | None = None
    delegated_user: str | None = None  # User to impersonate for domain-wide delegation
    webhooks: dict[str, str] = field(default_factory=dict)  # space_name -> webhook_url

    @classmethod
    def from_env(cls) -> "GoogleConfig":
        """Load configuration from environment variables."""
        service_account_file = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE")
        delegated_user = os.environ.get("GOOGLE_DELEGATED_USER")

        if not service_account_file:
            raise ValueError(
                "Missing required environment variable: GOOGLE_SERVICE_ACCOUNT_FILE. "
                "Set this to the path of your service account JSON key file."
            )

        # Parse webhooks: "general=url1,alerts=url2,handoffs=url3"
        webhooks: dict[str, str] = {}
        webhook_str = os.environ.get("GOOGLE_CHAT_WEBHOOKS", "")
        if webhook_str:
            for pair in webhook_str.split(","):
                if "=" in pair:
                    name, url = pair.split("=", 1)
                    webhooks[name.strip()] = url.strip()

        return cls(
            service_account_file=service_account_file,
            delegated_user=delegated_user,
            webhooks=webhooks,
        )


class GoogleProvider(CollaborationProvider):
    """Google Workspace collaboration provider.

    Integrates with:
    - Google Chat (spaces/messages)
    - Google Drive (documents/files)
    - Gmail (email)
    - Google Tasks
    - Admin SDK Directory (users)
    """

    def __init__(self, config: dict | None = None):
        """Initialize the Google Workspace provider.

        Args:
            config: Optional config dict. If not provided, loads from environment.
        """
        self._config = GoogleConfig.from_env()
        self._credentials = self._build_credentials()

        # Build service clients lazily
        self._chat_service = None
        self._drive_service = None
        self._gmail_service = None
        self._tasks_service = None
        self._admin_service = None

    def _build_credentials(self) -> service_account.Credentials:
        """Build service account credentials."""
        if self._config.service_account_file:
            credentials = service_account.Credentials.from_service_account_file(
                self._config.service_account_file,
                scopes=SCOPES,
            )
        elif self._config.service_account_info:
            credentials = service_account.Credentials.from_service_account_info(
                self._config.service_account_info,
                scopes=SCOPES,
            )
        else:
            raise ValueError("No service account credentials configured")

        # Apply domain-wide delegation if configured
        if self._config.delegated_user:
            credentials = credentials.with_subject(self._config.delegated_user)

        return credentials

    @property
    def chat(self):
        """Get Google Chat service client."""
        if not self._chat_service:
            self._chat_service = build("chat", "v1", credentials=self._credentials)
        return self._chat_service

    @property
    def drive(self):
        """Get Google Drive service client."""
        if not self._drive_service:
            self._drive_service = build("drive", "v3", credentials=self._credentials)
        return self._drive_service

    @property
    def gmail(self):
        """Get Gmail service client."""
        if not self._gmail_service:
            self._gmail_service = build("gmail", "v1", credentials=self._credentials)
        return self._gmail_service

    @property
    def tasks(self):
        """Get Google Tasks service client."""
        if not self._tasks_service:
            self._tasks_service = build("tasks", "v1", credentials=self._credentials)
        return self._tasks_service

    @property
    def admin(self):
        """Get Admin SDK Directory service client."""
        if not self._admin_service:
            self._admin_service = build(
                "admin", "directory_v1", credentials=self._credentials
            )
        return self._admin_service

    @property
    def name(self) -> str:
        return "google"

    # =========================================================================
    # Users & Directory (Admin SDK)
    # =========================================================================

    async def list_users(self, limit: int = 25) -> list[User]:
        """List users in the Google Workspace domain."""
        try:
            # Note: Requires domain-wide delegation and Admin SDK enabled
            results = (
                self.admin.users()
                .list(
                    customer="my_customer",
                    maxResults=limit,
                    orderBy="email",
                )
                .execute()
            )

            users = results.get("users", [])
            return [
                User(
                    id=user.get("id", ""),
                    display_name=user.get("name", {}).get("fullName", ""),
                    email=user.get("primaryEmail"),
                    department=user.get("organizations", [{}])[0].get("department")
                    if user.get("organizations")
                    else None,
                )
                for user in users
            ]
        except Exception as e:
            raise RuntimeError(f"Failed to list users: {e}")

    async def get_user(self, user_id: str) -> User:
        """Get a specific user by ID or email."""
        try:
            user = self.admin.users().get(userKey=user_id).execute()
            return User(
                id=user.get("id", ""),
                display_name=user.get("name", {}).get("fullName", ""),
                email=user.get("primaryEmail"),
                department=user.get("organizations", [{}])[0].get("department")
                if user.get("organizations")
                else None,
            )
        except Exception as e:
            raise RuntimeError(f"Failed to get user: {e}")

    # =========================================================================
    # Channels & Messaging (Google Chat)
    # =========================================================================

    async def list_channels(self, team_id: str | None = None) -> list[Channel]:
        """List Google Chat spaces."""
        try:
            results = self.chat.spaces().list().execute()
            spaces = results.get("spaces", [])

            return [
                Channel(
                    id=space.get("name", ""),  # e.g., "spaces/ABC123"
                    name=space.get("displayName", space.get("name", "")),
                    description=space.get("spaceDetails", {}).get("description"),
                    team_id=None,  # Google Chat doesn't have teams
                )
                for space in spaces
                if space.get("spaceType") in ("SPACE", "GROUP_CHAT")
            ]
        except Exception as e:
            raise RuntimeError(f"Failed to list spaces: {e}")

    async def get_messages(
        self,
        channel_id: str,
        limit: int = 20,
        team_id: str | None = None,
    ) -> list[Message]:
        """Get recent messages from a Google Chat space."""
        try:
            # channel_id should be the space name like "spaces/ABC123"
            space_name = (
                channel_id
                if channel_id.startswith("spaces/")
                else f"spaces/{channel_id}"
            )

            results = (
                self.chat.spaces()
                .messages()
                .list(parent=space_name, pageSize=limit)
                .execute()
            )

            messages: list[Message] = []
            for msg in results.get("messages", []):
                sender_name = "Unknown"
                if msg.get("sender", {}).get("displayName"):
                    sender_name = msg["sender"]["displayName"]

                messages.append(
                    Message(
                        id=msg.get("name", ""),
                        content=msg.get("text", ""),
                        sender=sender_name,
                        timestamp=msg.get("createTime", ""),
                        channel_id=channel_id,
                    )
                )

            return messages
        except Exception as e:
            raise RuntimeError(f"Failed to get messages: {e}")

    async def post_message(
        self,
        channel_name: str,
        message: str,
        title: str | None = None,
    ) -> bool:
        """Post a message to a Google Chat space.

        Uses webhook if available (simpler), otherwise uses the Chat API.
        """
        # Try webhook first (works without complex auth)
        if self._config.webhooks and channel_name in self._config.webhooks:
            webhook_url = self._config.webhooks[channel_name]

            if title:
                # Use card format for titled messages
                payload = {
                    "cards": [
                        {
                            "header": {"title": title},
                            "sections": [
                                {"widgets": [{"textParagraph": {"text": message}}]}
                            ],
                        }
                    ]
                }
            else:
                payload = {"text": message}

            async with httpx.AsyncClient() as client:
                response = await client.post(webhook_url, json=payload)
                return response.status_code == 200

        # Fall back to Chat API
        try:
            # Find the space by name
            spaces = await self.list_channels()
            space = next(
                (s for s in spaces if s.name.lower() == channel_name.lower()), None
            )

            if not space:
                raise ValueError(f"Space '{channel_name}' not found")

            body = {"text": f"*{title}*\n{message}" if title else message}

            self.chat.spaces().messages().create(
                parent=space.id,
                body=body,
            ).execute()

            return True
        except Exception as e:
            raise RuntimeError(f"Failed to post message: {e}")

    # =========================================================================
    # Documents & Files (Google Drive)
    # =========================================================================

    async def list_documents(
        self,
        folder_path: str | None = None,
        site_id: str | None = None,
    ) -> list[Document]:
        """List documents in Google Drive."""
        try:
            query_parts = ["trashed = false"]

            if folder_path and folder_path != "root":
                # folder_path could be a folder ID or 'root'
                query_parts.append(f"'{folder_path}' in parents")
            elif site_id:
                # site_id used as shared drive ID
                query_parts.append(f"'{site_id}' in parents")

            query = " and ".join(query_parts)

            results = (
                self.drive.files()
                .list(
                    q=query,
                    pageSize=100,
                    fields="files(id, name, mimeType, webViewLink, size, parents)",
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )

            return [
                Document(
                    id=f.get("id", ""),
                    name=f.get("name", ""),
                    path=folder_path or "/",
                    web_url=f.get("webViewLink"),
                    size=int(f.get("size", 0)) if f.get("size") else None,
                    is_folder=f.get("mimeType") == "application/vnd.google-apps.folder",
                )
                for f in results.get("files", [])
            ]
        except Exception as e:
            raise RuntimeError(f"Failed to list documents: {e}")

    async def upload_document(
        self,
        name: str,
        content: bytes | str,
        folder_path: str | None = None,
        site_id: str | None = None,
    ) -> Document:
        """Upload a document to Google Drive."""
        try:
            if isinstance(content, str):
                content = content.encode("utf-8")

            file_metadata: dict[str, str | list[str]] = {"name": name}

            # Set parent folder if specified
            if folder_path and folder_path != "root":
                file_metadata["parents"] = [folder_path]
            elif site_id:
                file_metadata["parents"] = [site_id]

            # Determine MIME type
            mime_type = "application/octet-stream"
            if name.endswith(".txt") or name.endswith(".md"):
                mime_type = "text/plain"
            elif name.endswith(".json"):
                mime_type = "application/json"
            elif name.endswith(".html"):
                mime_type = "text/html"

            media = MediaIoBaseUpload(
                io.BytesIO(content),
                mimetype=mime_type,
                resumable=True,
            )

            result = (
                self.drive.files()
                .create(
                    body=file_metadata,
                    media_body=media,
                    fields="id, name, webViewLink",
                    supportsAllDrives=True,
                )
                .execute()
            )

            return Document(
                id=result.get("id", ""),
                name=name,
                path=folder_path or "/",
                web_url=result.get("webViewLink"),
            )
        except Exception as e:
            raise RuntimeError(f"Failed to upload document: {e}")

    async def download_document(
        self,
        document_id: str,
        site_id: str | None = None,
    ) -> bytes:
        """Download a document from Google Drive."""
        try:
            # Get file metadata to check if it's a Google Doc
            file_meta = (
                self.drive.files().get(fileId=document_id, fields="mimeType").execute()
            )

            mime_type = file_meta.get("mimeType", "")

            # Google Docs need to be exported
            if mime_type.startswith("application/vnd.google-apps"):
                export_mime = "text/plain"
                if "document" in mime_type:
                    export_mime = "text/plain"
                elif "spreadsheet" in mime_type:
                    export_mime = "text/csv"
                elif "presentation" in mime_type:
                    export_mime = "text/plain"

                content = (
                    self.drive.files()
                    .export(fileId=document_id, mimeType=export_mime)
                    .execute()
                )
            else:
                content = self.drive.files().get_media(fileId=document_id).execute()

            return content if isinstance(content, bytes) else content.encode("utf-8")
        except Exception as e:
            raise RuntimeError(f"Failed to download document: {e}")

    # =========================================================================
    # Tasks (Google Tasks)
    # =========================================================================

    async def list_tasks(self, plan_id: str | None = None) -> list[Task]:
        """List Google Tasks.

        Args:
            plan_id: Task list ID (if None, uses default task list)
        """
        try:
            if not plan_id:
                # Get default task list
                task_lists = self.tasks.tasklists().list().execute()
                lists = task_lists.get("items", [])
                if not lists:
                    return []
                plan_id = lists[0].get("id")

            results = self.tasks.tasks().list(tasklist=plan_id).execute()

            return [
                Task(
                    id=task.get("id", ""),
                    title=task.get("title", ""),
                    status="complete"
                    if task.get("status") == "completed"
                    else "pending",
                    due_date=task.get("due"),
                )
                for task in results.get("items", [])
            ]
        except Exception as e:
            raise RuntimeError(f"Failed to list tasks: {e}")

    # =========================================================================
    # Email (Gmail)
    # =========================================================================

    async def send_email(
        self,
        to: list[str],
        subject: str,
        body: str,
        from_user: str | None = None,
    ) -> bool:
        """Send an email via Gmail.

        Note: Requires domain-wide delegation with Gmail send scope.
        """
        try:
            message = MIMEText(body)
            message["to"] = ", ".join(to)
            message["subject"] = subject

            if from_user:
                message["from"] = from_user

            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

            self.gmail.users().messages().send(
                userId="me",
                body={"raw": raw},
            ).execute()

            return True
        except Exception as e:
            raise RuntimeError(f"Failed to send email: {e}")
