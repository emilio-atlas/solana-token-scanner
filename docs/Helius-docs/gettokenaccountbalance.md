# getTokenAccountBalance

Returns the token balance of an SPL Token account.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getTokenAccountBalance" |
| params | array | Yes | Array containing the token account address and optional config |

### Params Array

1. **pubkey** (string, required): Solana SPL token account address to query for balance information, as a base-58 encoded string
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
    "method": "getTokenAccountBalance",
    "params": ["3emsAVdmGKERbHjmGfQ6oZ1e35dkf5iYcS6U4CPKFVaa"]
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
      "amount": "9864",
      "decimals": 2,
      "uiAmount": 98.64,
      "uiAmountString": "98.64"
    }
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.slot | number | The slot at which data was fetched |
| value.amount | string | Raw token amount as a string (without decimals) |
| value.decimals | number | Number of decimal places for the token |
| value.uiAmount | number | Token amount as a floating point number |
| value.uiAmountString | string | Token amount as a string with decimals |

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
- Query the specific token account address, not the wallet address
