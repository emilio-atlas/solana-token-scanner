# accountSubscribe

Subscribe to an account to receive notifications when the lamports or data for a given account public key changes.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| pubkey | string | Yes | Account Pubkey, as base-58 encoded string |
| encoding | string | No | Encoding format for account data |
| commitment | string | No | Commitment level (finalized, confirmed, processed) |

### Encoding Options

| Value | Description |
|-------|-------------|
| `base58` | Slow, legacy encoding |
| `base64` | Standard binary encoding |
| `base64+zstd` | Compressed binary encoding |
| `jsonParsed` | Human-readable JSON (uses program-specific parsers) |

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "accountSubscribe",
  "params": [
    "CM78CPUeXjn8o3yroDHxUtKsZZgoy4GPkPPXfouKNH12",
    {
      "encoding": "jsonParsed",
      "commitment": "finalized"
    }
  ]
}
```

## Response

### Subscription Confirmation

```json
{
  "jsonrpc": "2.0",
  "result": 23784,
  "id": 1
}
```

The `result` value is the subscription ID needed to unsubscribe.

### Notification (base58)

```json
{
  "jsonrpc": "2.0",
  "method": "accountNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5199307
      },
      "value": {
        "data": ["base58-encoded-data", "base58"],
        "executable": false,
        "lamports": 33594,
        "owner": "11111111111111111111111111111111",
        "rentEpoch": 635,
        "space": 80
      }
    },
    "subscription": 23784
  }
}
```

### Notification (jsonParsed)

```json
{
  "jsonrpc": "2.0",
  "method": "accountNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5199307
      },
      "value": {
        "data": {
          "program": "spl-token",
          "parsed": {
            "type": "account",
            "info": {
              "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
              "owner": "...",
              "tokenAmount": {
                "amount": "1000000",
                "decimals": 6,
                "uiAmount": 1.0
              }
            }
          }
        },
        "executable": false,
        "lamports": 33594,
        "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "rentEpoch": 635,
        "space": 165
      }
    },
    "subscription": 23784
  }
}
```

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'accountSubscribe',
    params: [
      'CM78CPUeXjn8o3yroDHxUtKsZZgoy4GPkPPXfouKNH12',
      { encoding: 'jsonParsed', commitment: 'finalized' }
    ]
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'accountNotification') {
    console.log('Account updated:', message.params.result.value);
  }
});
```

## Related Methods

- [accountUnsubscribe](./accountunsubscribe.md) - Unsubscribe from account notifications
