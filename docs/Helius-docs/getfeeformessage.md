# getFeeForMessage

Get the fee the network will charge for a particular Message.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getFeeForMessage" |
| params | array | Yes | Array containing the message and optional config |

### Params Array

1. **message** (string, required): Base-64 encoded serialized Solana transaction message to calculate the exact fee for
2. **config** (object, optional): Configuration object containing:
   - `commitment` (string): Commitment level
   - `minContextSlot` (number): The minimum slot at which the request can be evaluated

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getFeeForMessage",
    "params": ["AQABAgIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEBAQAA"]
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
      "slot": 5068
    },
    "value": 5000
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.slot | number | The slot at which the fee was calculated |
| value | integer/null | Exact transaction fee in lamports required to process this specific message |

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
- Returns null if the message's blockhash has expired
- 1 SOL = 1,000,000,000 lamports
