# Solana RPC URLs and Endpoints

Helius provides multiple endpoint types to suit different application needs. This guide outlines all available connection options for interacting with the Helius API.

## Solana RPC Endpoints

Standard, high-performance RPC endpoints providing full Solana API compatibility with enhanced reliability and throughput. These endpoints support all Solana JSON-RPC methods and now **use staked connections by default** for all paid plans, providing optimal transaction landing rates.

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `https://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `https://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** Staked Transactions Are the New Default - Transactions sent through Helius will automatically use staked connections for all paid plans, providing you with the highest transaction landing rates.

## Secure RPC Endpoints

These URLs are specifically masked and IP rate-limited at 5 TPS, making them safe to use directly from frontend applications without exposing your API credits:

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `https://abc-456-fast-mainnet.helius-rpc.com` |
| **Devnet** | `https://123-xyz-fast-devnet.helius-rpc.com` |

## Staked Connection Endpoints (Deprecated)

> **Deprecated:** The staked endpoint (`staked.helius-rpc.com`) has been deprecated. Use the regular endpoint instead (`mainnet.helius-rpc.com`) which now uses staked connections by default for all paid plans.

**Benefits of staked connections:**
- **Cost**: 1 credit per `sendTransaction` request (reduced from 10 credits)
- **Automatic optimization**: All transactions are sent over optimized network infrastructure (Asia, Europe, and North America)
- **Higher landing rates**: Guaranteed access to staked connections during market congestion
- **No code changes required**: Existing applications automatically benefit from staked connections

## Solana WebSocket Endpoints

Standard WebSocket endpoints that provide real-time data streaming according to the Solana WebSocket protocol. These endpoints support all standard Solana WebSocket subscription methods.

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

### Key Features

- **Supported subscriptions**: `accountSubscribe`, `programSubscribe`, `signatureSubscribe`, `slotSubscribe`, `logsSubscribe`, and more
- **Protocol compatibility**: Fully compatible with Solana's standard WebSocket API
- **Best for**: Applications that need to monitor account changes, track transaction confirmations, or receive real-time updates on blockchain activity
- **Connection management**: Implement periodic pings every 30-60 seconds to maintain active connections

## Geyser Enhanced WebSocket Endpoints

Enhanced WebSockets offer faster response times than traditional RPC WebSockets and provide real-time transaction and account updates directly to your applications.

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://atlas-mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://atlas-devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

### Key Features

- **Available for**: Business and professional plans only (not the same as Yellowstone Geyser, which requires a Dedicated Node)
- **Subscription methods**: Supports `transactionSubscribe` and `accountSubscribe`
- **Connection management**: WebSockets have a 10-minute inactivity timer; implement health checks and send pings every minute to keep connections alive
- **Current status**: In beta, occasionally may experience delayed data

## Endpoint Summary

| Type | Mainnet | Devnet | Use Case |
|------|---------|--------|----------|
| **RPC HTTP** | `https://mainnet.helius-rpc.com` | `https://devnet.helius-rpc.com` | Standard API calls |
| **RPC WebSocket** | `wss://mainnet.helius-rpc.com` | `wss://devnet.helius-rpc.com` | Real-time subscriptions |
| **Enhanced WS** | `wss://atlas-mainnet.helius-rpc.com` | `wss://atlas-devnet.helius-rpc.com` | High-performance streaming |

## Resources

- [Helius Dashboard](https://dashboard.helius.dev) - Get your API key
- [Authentication Guide](./authentication.md) - Secure your API requests
- [WebSocket Methods](./websocket-methods.md) - Real-time subscription reference
