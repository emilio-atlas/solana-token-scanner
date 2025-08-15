# getBlocks

Returns a list of confirmed blocks between two slots.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getBlocks" |
| params | array | Yes | Array containing start slot, optional end slot, and optional config |

### Params Array

1. **start_slot** (integer, required): Start slot
2. **end_slot** (integer, optional): End slot (must be no more than 500,000 blocks higher than start_slot)
3. **config** (object, optional): Configuration object containing:
   - `commitment` (string): Commitment level (processed, confirmed, finalized)

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getBlocks",
    "params": [5, 10, {"commitment": "finalized"}]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": [5, 6, 7, 8, 9, 10]
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | array | List of confirmed blocks between start_slot and end_slot |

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
- Maximum range of 500,000 blocks
- Returns only confirmed blocks (skipped slots are not included)
