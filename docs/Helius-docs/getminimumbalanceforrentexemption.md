# getMinimumBalanceForRentExemption

Returns the minimum balance required to make an account rent exempt.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getMinimumBalanceForRentExemption" |
| params | array | Yes | Array containing the data size and optional config object |

### Params Array

1. **dataSize** (number, required): The account's data length in bytes
2. **config** (object, optional): Configuration object containing:
   - `commitment` (string): Commitment level

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getMinimumBalanceForRentExemption",
    "params": [
      50
    ]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": 500
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | integer | Minimum SOL balance in lamports required to make an account with this data size permanently rent-exempt |

### Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad Request |
| 401 | Unauthorized - Invalid API key |
| 429 | Rate limit exceeded |
| 500 | Internal Server Error |
| 503 | Service Unavailable |
| 504 | Gateway Timeout |

## Notes

- Requires a valid Helius API key
- The returned value is in lamports
- Use this to calculate how much SOL is needed when creating new accounts
