# getMultipleAccounts

Returns the account information for a list of Pubkeys.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getMultipleAccounts" |
| params | array | Yes | Array containing pubkeys array and optional config object |

### Params Array

1. **pubkeys** (array of strings, required): Array of Solana account addresses (up to 100) to fetch in a single optimized batch request
2. **config** (object, optional): Configuration object containing:
   - `encoding` (string): Encoding format for account data
   - `commitment` (string): Commitment level
   - `changedSinceSlot` (number): Returns only accounts modified at or after this slot

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getMultipleAccounts",
    "params": [
      [
        "vines1vzrYbzLMRdu58ou5XTby4qAqVRLmqo36NKPTg",
        "4fYNw3dojWmQ4dXtSGE9epjRGy9pFSx62YypT7avPYvA"
      ]
    ]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": {
    "context": {
      "apiVersion": "2.0.15",
      "slot": 341197247
    },
    "value": [
      {
        "lamports": 1000000,
        "owner": "11111111111111111111111111111111",
        "data": ["", "base58"],
        "executable": false,
        "rentEpoch": 0,
        "space": 0
      },
      null
    ]
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.apiVersion | string | The API version |
| context.slot | number | The slot at which data was fetched |
| value | array | Array of account objects or null for accounts that don't exist |

### Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad Request |
| 401 | Unauthorized - Invalid API key |
| 429 | Rate limit exceeded |
| 500 | Internal Server Error |
| 503 | Service Unavailable |
| 504 | Gateway Timeout |

## New Feature

`getMultipleAccounts` now supports the `changedSinceSlot` parameter for incremental updates. When specified, the method returns only accounts that have been modified at or after the given slot number. For accounts that exist but haven't changed since the specified slot, the response will contain `status: "unchanged"`.

## Notes

- Requires a valid Helius API key
- Maximum of 100 accounts per request
- Returns null for accounts that don't exist
