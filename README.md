# amplifier-module-tool-google

Google Workspace collaboration module for Amplifier. Provides integration with Google Chat, Drive, Gmail, and Tasks.

## Features

- **Google Chat** - Post/read messages in spaces via webhooks and API
- **Google Drive** - Upload/download/list documents and files
- **Gmail** - Send email notifications
- **Google Tasks** - List and manage tasks
- **Admin SDK** - List users in your Workspace domain

## Installation

```bash
pip install amplifier-module-tool-google
```

Or from source:
```bash
pip install git+https://github.com/michaeljabbour/amplifier-module-tool-google
```

## Configuration

### Required Environment Variables

```bash
# Path to your service account JSON key file
export GOOGLE_SERVICE_ACCOUNT_FILE="/path/to/service-account.json"

# Optional: User email for domain-wide delegation
export GOOGLE_DELEGATED_USER="admin@yourdomain.com"
```

### Optional: Chat Webhooks (Recommended for Posting)

```bash
export GOOGLE_CHAT_WEBHOOKS="general=https://chat.googleapis.com/v1/spaces/.../messages?key=...,alerts=https://..."
```

## Google Cloud Setup

### 1. Create a Google Cloud Project

1. Go to https://console.cloud.google.com
2. Create a new project or select an existing one
3. Note your project ID

### 2. Enable Required APIs

Enable these APIs in your project:

| API | Purpose | Console Link |
|-----|---------|--------------|
| **Admin SDK API** | User directory | [Enable](https://console.cloud.google.com/apis/library/admin.googleapis.com) |
| **Google Chat API** | Spaces and messaging | [Enable](https://console.cloud.google.com/apis/library/chat.googleapis.com) |
| **Google Drive API** | Documents and files | [Enable](https://console.cloud.google.com/apis/library/drive.googleapis.com) |
| **Gmail API** | Email | [Enable](https://console.cloud.google.com/apis/library/gmail.googleapis.com) |
| **Tasks API** | Task management | [Enable](https://console.cloud.google.com/apis/library/tasks.googleapis.com) |

### 3. Create a Service Account

1. Go to **IAM & Admin** → **Service Accounts**
2. Click **+ Create Service Account**
3. Name it (e.g., "amplifier-collaboration")
4. Click **Create and Continue**
5. Skip role assignment (we'll use domain-wide delegation)
6. Click **Done**

### 4. Create Service Account Key

1. Click on your new service account
2. Go to **Keys** tab
3. Click **Add Key** → **Create new key**
4. Choose **JSON** format
5. Save the downloaded file securely
6. Set `GOOGLE_SERVICE_ACCOUNT_FILE` to its path

### 5. Enable Domain-Wide Delegation

1. On the service account page, click **Edit**
2. Check **Enable Google Workspace Domain-wide Delegation**
3. Click **Save**
4. Note the **Client ID** (you'll need this next)

### 6. Configure Workspace Admin Console

1. Go to https://admin.google.com
2. Navigate to **Security** → **API Controls** → **Domain-wide Delegation**
3. Click **Add new**
4. Enter the **Client ID** from step 5
5. Add these OAuth scopes:

```
https://www.googleapis.com/auth/admin.directory.user.readonly
https://www.googleapis.com/auth/chat.spaces.readonly
https://www.googleapis.com/auth/chat.messages
https://www.googleapis.com/auth/chat.messages.create
https://www.googleapis.com/auth/drive
https://www.googleapis.com/auth/gmail.send
https://www.googleapis.com/auth/tasks
```

6. Click **Authorize**

### 7. Set Up Chat Webhooks (Easiest for Posting)

For simple message posting, webhooks are easier than the API:

1. Open Google Chat
2. Go to the space you want to post to
3. Click the space name → **Apps & integrations**
4. Click **+ Add webhooks**
5. Name it (e.g., "Amplifier Bot")
6. Copy the webhook URL
7. Add to `GOOGLE_CHAT_WEBHOOKS` environment variable

## Usage

### With Amplifier Bundle

```yaml
# In your bundle
tools:
  - module: tool-collab-core
    source: git+https://github.com/michaeljabbour/amplifier-module-tool-collab-core
  - module: tool-google
    source: git+https://github.com/michaeljabbour/amplifier-module-tool-google
```

### Direct Python Usage

```python
import asyncio
from amplifier_module_tool_google import GoogleProvider

async def main():
    provider = GoogleProvider()
    
    # List users in your Workspace domain
    users = await provider.list_users(limit=5)
    for user in users:
        print(f"  {user.display_name} ({user.email})")
    
    # Post to Google Chat space
    await provider.post_message("general", "Hello from Amplifier!", "Status Update")
    
    # Upload to Google Drive
    doc = await provider.upload_document(
        "report.md",
        "# Report\n\nContent here...",
        folder_path="root"  # or a folder ID
    )
    print(f"Uploaded: {doc.web_url}")
    
    # Send email via Gmail
    await provider.send_email(
        to=["recipient@example.com"],
        subject="Hello",
        body="This is a test email from Amplifier."
    )

asyncio.run(main())
```

### Via Core Module

```python
from amplifier_module_tool_collab_core import get_provider
import amplifier_module_tool_google  # Registers 'google' provider

provider = get_provider("google")
await provider.post_message("general", "Hello!")
```

## Capabilities

| Feature | Method | Notes |
|---------|--------|-------|
| List users | `list_users()` | Workspace directory |
| Get user | `get_user(id)` | By ID or email |
| List spaces | `list_channels()` | Google Chat spaces |
| Read messages | `get_messages()` | Chat history |
| Post message | `post_message()` | Via webhook (preferred) or API |
| List documents | `list_documents()` | Google Drive |
| Upload document | `upload_document()` | Google Drive |
| Download document | `download_document()` | Google Drive |
| List tasks | `list_tasks()` | Google Tasks |
| Send email | `send_email()` | Gmail |

## Troubleshooting

### "Access Not Configured" Error

Enable the required API in your Google Cloud project console.

### "Delegation denied" Error

1. Verify domain-wide delegation is enabled on the service account
2. Check that all required scopes are authorized in Admin Console
3. Ensure `GOOGLE_DELEGATED_USER` is set to a valid admin email

### "Insufficient Permission" Error

The service account needs domain-wide delegation authorized by a Workspace admin. Follow steps 5-6 in the setup guide.

### Chat Messages Not Posting

- **With webhooks**: Verify the webhook URL is correct and the webhook is still active
- **With API**: Ensure the Chat API is enabled and the service account has been added to the space

## License

MIT
