# getTransactionCount

Returns the current Transaction count from the ledger.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getTransactionCount" |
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
    "method": "getTransactionCount",
    "params": [
      {
        "commitment": "finalized"
      }
    ]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": 268
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | integer | Total number of transactions processed by the Solana blockchain since network inception |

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
- Returns the total transaction count for the entire network
