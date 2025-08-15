# getTokenSupply

Returns the total supply of an SPL Token type.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getTokenSupply" |
| params | array | Yes | Array containing the token mint address and optional config |

### Params Array

1. **mint** (string, required): Solana token mint address to retrieve supply metrics for (SPL token's unique identifier)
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
    "method": "getTokenSupply",
    "params": ["7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"]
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
      "slot": 1114
    },
    "value": {
      "amount": "100000",
      "decimals": 2,
      "uiAmount": 1000,
      "uiAmountString": "1000"
    }
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.slot | number | The slot at which data was fetched |
| value.amount | string | Raw total supply as a string |
| value.decimals | number | Number of decimal places |
| value.uiAmount | number | Human-readable total supply |
| value.uiAmountString | string | Human-readable total supply as string |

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
- Returns the total minted supply of the token
