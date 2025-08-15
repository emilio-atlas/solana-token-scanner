# getSlot

Returns the slot that has reached the given or default commitment level.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getSlot" |
| params | array | No | Optional configuration object |

### Params Array (Optional)

1. **config** (object, optional): Configuration object containing:
   - `commitment` (string): Commitment level (processed, confirmed, finalized)
   - `minContextSlot` (number): The minimum slot at which the request can be evaluated

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getSlot",
    "params": [{"commitment": "finalized"}]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": 1234
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | integer | Current Solana blockchain slot number representing the network's height and progress |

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
- Slot numbers increase monotonically
- Each slot is approximately 400ms
