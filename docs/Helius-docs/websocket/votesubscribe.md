# voteSubscribe

Subscribe to receive notification anytime a new vote is observed in gossip.

> **Warning:** This subscription is unstable. Results may not be reliable.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

No parameters required.

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "voteSubscribe"
}
```

## Response

### Subscription Confirmation

```json
{
  "jsonrpc": "2.0",
  "result": 0,
  "id": 1
}
```

The `result` value is the subscription ID needed to unsubscribe.

### Notification Format

```json
{
  "jsonrpc": "2.0",
  "method": "voteNotification",
  "params": {
    "result": {
      "hash": "8Rshv2oMkPu5E4opXTRyNimHgRKUCMC1K3dMkSFpJuVL",
      "slots": [1, 2],
      "timestamp": null,
      "signature": "5h6xBEauJ3PK6SWCZ1PGjBvj8vDdWG3KpwATGy1ARAXFSDwt8GFXM7W5Ncn16wmqokgpiKRLuS83KUxyZyv2sUYv",
      "votePubkey": "Vote111111111111111111111111111111111111111"
    },
    "subscription": 0
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| hash | string | The vote hash |
| slots | array[number] | The slots covered by this vote |
| timestamp | number \| null | Timestamp of the vote |
| signature | string | The transaction signature |
| votePubkey | string | The validator's vote account public key |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'voteSubscribe'
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'voteNotification') {
    const { votePubkey, slots, signature } = message.params.result;
    console.log(`Vote from ${votePubkey} for slots ${slots.join(', ')}`);
  }
});
```

## Use Cases

- **Validator Monitoring**: Track validator voting activity
- **Consensus Analysis**: Analyze vote patterns across the network
- **Research**: Study network consensus behavior

## Related Methods

- [voteUnsubscribe](./voteunsubscribe.md) - Unsubscribe from vote notifications
