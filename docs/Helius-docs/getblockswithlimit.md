# getBlocksWithLimit

Returns a list of confirmed blocks starting at the given slot.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getBlocksWithLimit" |
| params | array | Yes | Array containing start slot and limit |

### Params Array

1. **start_slot** (integer, required): Start slot
2. **limit** (integer, required): Number of blocks to return (maximum 500,000)
3. **config** (object, optional): Configuration object containing:
   - `commitment` (string): Commitment level

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getBlocksWithLimit",
    "params": [5, 3]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": [5, 6, 7]
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | array | Ordered list of confirmed Solana block slot numbers in ascending sequence starting from the requested slot |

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
- Maximum limit of 500,000 blocks
- Returns only confirmed blocks
