# getSignatureStatuses

Returns the statuses of a list of signatures. Each signature must be a txid, the first signature of a transaction.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getSignatureStatuses" |
| params | array | Yes | Array containing signatures array and optional config |

### Params Array

1. **signatures** (array, required): Array of transaction signatures (up to 256), as base-58 encoded strings
2. **config** (object, optional): Configuration object containing:
   - `searchTransactionHistory` (boolean): If true, searches the full transaction history

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getSignatureStatuses",
    "params": [
      ["5VERv8NMvzbJMEkV8xnrLkEaWRtSz9CosKDYjCJjBRnbJLgp8uirBgmQpjKhoR4tjF3ZpRzrFmBV6UjKdiSZkQUW"],
      {"searchTransactionHistory": true}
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
      "slot": 82
    },
    "value": [
      {
        "slot": 48,
        "confirmations": 48,
        "err": null,
        "confirmationStatus": "finalized"
      },
      null
    ]
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.slot | number | The slot at which data was fetched |
| value | array | Array of status objects (null for unknown signatures) |
| value[].slot | number | The slot the transaction was processed |
| value[].confirmations | number/null | Number of blocks since signature confirmation, null if finalized |
| value[].err | object/null | Error if transaction failed, null if succeeded |
| value[].confirmationStatus | string | Transaction confirmation status (processed, confirmed, finalized) |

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
- Maximum of 256 signatures per request
- Without searchTransactionHistory, only recent transactions are searched
