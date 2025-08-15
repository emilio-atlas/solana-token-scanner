# Authentication

Helius API uses API keys to authenticate requests. Every API request must include your API key to verify your identity and permissions.

> **Warning:** Your API key is sensitive information that grants access to your Helius account. Never expose it in client-side code, public repositories, or browser-accessible areas.

## Getting Started

### 1. Create Your API Key

1. **Sign up or log in**: Create an account on the [Helius Dashboard](https://dashboard.helius.dev) or log in to your existing account.
2. **Navigate to API Keys**: Go to the **API Keys** section in your dashboard sidebar.
3. **Generate a new key**: Click **Create New API Key** and provide a descriptive name for your project (e.g., "Production App", "Development Environment").
4. **Copy and secure your key**: Copy your API key immediately and store it securely. You won't be able to see it again once you navigate away.

### 2. Using Your API Key

Include your API key as a query parameter in all requests:

#### cURL

```bash
curl "https://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY" \
  -X POST \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"getAccountInfo","params":["ACCOUNT_ADDRESS"]}'
```

#### JavaScript

```javascript
const url = `https://mainnet.helius-rpc.com/?api-key=${YOUR_API_KEY}`;
const response = await fetch(url, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'getAccountInfo',
    params: ['ACCOUNT_ADDRESS']
  })
});
```

#### Python

```python
import requests

url = f"https://mainnet.helius-rpc.com/?api-key={YOUR_API_KEY}"
payload = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "getAccountInfo",
    "params": ["ACCOUNT_ADDRESS"]
}
response = requests.post(url, json=payload)
```

## Security Best Practices

### Environment Variables

Store your API key in environment variables, not in your source code.

```bash
export HELIUS_API_KEY="your-api-key-here"
```

### IP Restrictions

Set up IP restrictions for your API keys in the dashboard to limit access to specific IP addresses or ranges.

### Separate Keys

Use different API keys for development, staging, and production environments to isolate usage and improve security.

### Monitor Usage

Regularly check your API usage in the dashboard to detect unusual patterns or potential security issues.

## Secret Management Examples

### Node.js

```javascript
// Use environment variables
const apiKey = process.env.HELIUS_API_KEY;

// Or use a secrets manager
const { SecretManagerServiceClient } = require('@google-cloud/secret-manager');
const client = new SecretManagerServiceClient();

async function getApiKey() {
  const [version] = await client.accessSecretVersion({
    name: 'projects/PROJECT_ID/secrets/helius-api-key/versions/latest',
  });
  return version.payload.data.toString();
}
```

### Python

```python
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
api_key = os.getenv('HELIUS_API_KEY')

# Or use AWS Secrets Manager
import boto3

def get_secret():
    client = boto3.client('secretsmanager')
    response = client.get_secret_value(SecretId='helius-api-key')
    return response['SecretString']
```

### Docker

```dockerfile
# In your Dockerfile
ENV HELIUS_API_KEY=""

# Or use Docker secrets
RUN --mount=type=secret,id=helius_key \
    cat /run/secrets/helius_key > /app/api_key.txt
```

## Rate Limits & Usage

> **Note:** Rate limits vary by subscription plan. Monitor your usage in the [Helius Dashboard](https://dashboard.helius.dev) to ensure you stay within your allocated limits.

### Understanding Rate Limits

- **Requests per second**: Based on your subscription tier
- **Monthly request quota**: Total requests allowed per billing cycle
- **Burst allowance**: Short-term spikes above your base rate limit

### Handling Rate Limits

#### JavaScript

```javascript
async function makeRequest(url, data) {
  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    
    if (response.status === 429) {
      const retryAfter = response.headers.get('Retry-After');
      console.log(`Rate limited. Retry after ${retryAfter} seconds`);
      await new Promise(resolve => setTimeout(resolve, retryAfter * 1000));
      return makeRequest(url, data); // Retry
    }
    
    return response.json();
  } catch (error) {
    console.error('Request failed:', error);
    throw error;
  }
}
```

#### Python

```python
import time
import requests

def make_request(url, data):
    try:
        response = requests.post(url, json=data)
        
        if response.status_code == 429:
            retry_after = int(response.headers.get('Retry-After', 60))
            print(f"Rate limited. Waiting {retry_after} seconds...")
            time.sleep(retry_after)
            return make_request(url, data)  # Retry
        
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Request failed: {e}")
        raise
```

## Troubleshooting

### Invalid API Key Error

**Symptoms**: 401 Unauthorized or "Invalid API Key" errors

**Solutions**:
- Verify your API key is correct and hasn't been regenerated
- Check that you're including the API key as a query parameter: `?api-key=YOUR_KEY`
- Ensure there are no extra spaces or characters in your API key
- Confirm your API key hasn't expired or been revoked

### Rate Limit Exceeded

**Symptoms**: 429 Too Many Requests errors

**Solutions**:
- Check your current usage in the dashboard
- Implement exponential backoff in your retry logic
- Consider upgrading your plan for higher limits
- Optimize your requests to reduce unnecessary calls

### Forbidden Access

**Symptoms**: 403 Forbidden errors

**Solutions**:
- Verify IP restrictions aren't blocking your requests
- Check that your subscription includes access to the endpoint
- Ensure your API key has the necessary permissions

## Resources

- [Helius Dashboard](https://dashboard.helius.dev) - Manage API keys and monitor usage
- [Endpoints Reference](./endpoints.md) - All available endpoints
- [Rate Limits](./rate-limits.md) - Detailed rate limit information
- [Discord Support](https://discord.com/invite/6GXdee3gBj) - Community help
