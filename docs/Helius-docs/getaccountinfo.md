# getAccountInfo

Returns all information associated with the account of provided Pubkey.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getAccountInfo" |
| params | array | Yes | Array containing the account pubkey and optional config object |

### Params Array

1. **pubkey** (string, required): Pubkey of account to query, as a base-58 encoded string
2. **config** (object, optional): Configuration object containing:
   - `encoding` (string): Encoding format for account data (base58, base64, jsonParsed)
   - `commitment` (string): Commitment level (processed, confirmed, finalized)
   - `changedSinceSlot` (number): Returns only accounts modified at or after this slot

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "getAccountInfo",
    "params": [
      "83astBRguLMdt2h5U1Tpdq5tjFoJ6noeGwaY3mDLVcri",
      {
        "encoding": "base58"
      }
    ]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "result": {
    "context": {
      "apiVersion": "2.0.15",
      "slot": 341197053
    },
    "value": {
      "lamports": 88849814690250,
      "owner": "11111111111111111111111111111111",
      "data": ["", "base58"],
      "executable": false,
      "rentEpoch": 18446744073709552000,
      "space": 0
    }
  },
  "id": 1
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.apiVersion | string | The API version |
| context.slot | number | The slot at which data was fetched |
| value.lamports | number | Number of lamports assigned to this account |
| value.owner | string | Base-58 encoded pubkey of the program this account is assigned to |
| value.data | array | Data associated with the account, either as encoded binary data or JSON format |
| value.executable | boolean | Whether the account contains a program |
| value.rentEpoch | number | The epoch at which this account will next owe rent |
| value.space | number | The data size of the account |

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

`getAccountInfo` now supports the `changedSinceSlot` parameter for incremental updates. When specified, the method returns only accounts that have been modified at or after the given slot number. For accounts that exist but haven't changed since the specified slot, the response will contain `status: "unchanged"`.

## Notes

- Requires a valid Helius API key
- Results are affected by the commitment level specified
