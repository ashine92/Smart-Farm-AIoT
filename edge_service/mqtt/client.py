"""
Asynchronous MQTT Client for edge service communication with ThingsBoard.
"""

import asyncio
import json
import logging
import ssl
from typing import Any, Callable, Coroutine, Dict, Optional

import aiomqtt
from aiomqtt.client import Client

logger = logging.getLogger(__name__)

# RPC Handler signature: async function that takes params dict and returns a dict/Any
RPCHandler = Callable[[Dict[str, Any]], Coroutine[Any, Any, Any]]


class AsyncMQTTClient:
    """Asynchronous MQTT Client for publishing telemetry and receiving RPC commands."""

    def __init__(
        self,
        host: str,
        port: int,
        token: str,
        use_tls: bool = False,
        ca_certs: Optional[str] = None,
        qos: int = 1,
    ) -> None:
        self.host = host
        self.port = port
        self.token = token
        self.use_tls = use_tls
        self.ca_certs = ca_certs
        self.qos = qos

        self.client_id = f"edge_node_{token[:5]}"
        self.rpc_handlers: Dict[str, RPCHandler] = {}
        self.connected = False
        
        # We will hold the connection context manager instance here
        self._client_context: Optional[Client] = None
        self._listen_task: Optional[asyncio.Task] = None

    def register_rpc_handler(self, method: str, handler: RPCHandler) -> None:
        """Register an async handler for a specific RPC method."""
        self.rpc_handlers[method] = handler

    async def connect_and_listen(self) -> None:
        """Connect to the MQTT broker and start listening for RPC commands."""
        tls_context = None
        if self.use_tls:
            tls_context = ssl.create_default_context()
            if self.ca_certs:
                tls_context.load_verify_locations(cafile=self.ca_certs)
            else:
                tls_context.check_hostname = False
                tls_context.verify_mode = ssl.CERT_NONE

        reconnect_interval = 3

        while True:
            try:
                logger.info(
                    f"Connecting to MQTT broker at {self.host}:{self.port} (TLS: {self.use_tls})"
                )
                async with aiomqtt.Client(
                    hostname=self.host,
                    port=self.port,
                    username=self.token,
                    password=self.token,  # TB usually expects token as username, but some configs require both
                    client_id=self.client_id,
                    tls_context=tls_context,
                    keepalive=60,
                ) as client:
                    self._client_context = client
                    self.connected = True
                    logger.info("Connected to MQTT broker successfully.")

                    # Subscribe to ThingsBoard RPC topic
                    rpc_topic = "v1/devices/me/rpc/request/+"
                    await client.subscribe(rpc_topic, qos=self.qos)
                    logger.info(f"Subscribed to RPC topic: {rpc_topic}")

                    # Reset reconnect interval
                    reconnect_interval = 3

                    # Process incoming messages
                    async for message in client.messages:
                        await self._handle_message(message)

            except aiomqtt.MqttError as error:
                self.connected = False
                logger.error(f"MQTT Error: {error}. Reconnecting in {reconnect_interval}s...")
                await asyncio.sleep(reconnect_interval)
                reconnect_interval = min(reconnect_interval * 2, 60)
            except asyncio.CancelledError:
                logger.info("MQTT connection loop cancelled.")
                self.connected = False
                break
            except Exception as e:
                self.connected = False
                logger.error(f"Unexpected MQTT error: {e}. Reconnecting in {reconnect_interval}s...")
                await asyncio.sleep(reconnect_interval)
                reconnect_interval = min(reconnect_interval * 2, 60)

    async def _handle_message(self, message: aiomqtt.Message) -> None:
        """Handle incoming MQTT messages (RPC commands)."""
        topic = message.topic.value
        if not topic.startswith("v1/devices/me/rpc/request/"):
            return

        try:
            request_id = topic.split("/")[-1]
            payload_str = message.payload.decode() if isinstance(message.payload, bytes) else message.payload
            payload = json.loads(payload_str)
            
            method = payload.get("method")
            params = payload.get("params", {})

            logger.info(f"Received RPC request: {method} ({request_id})")

            if method in self.rpc_handlers:
                # Execute the registered async handler
                result = await self.rpc_handlers[method](params)
                
                # Send RPC response back to ThingsBoard
                response_topic = f"v1/devices/me/rpc/response/{request_id}"
                if self._client_context:
                    await self._client_context.publish(
                        response_topic, 
                        payload=json.dumps(result), 
                        qos=self.qos
                    )
            else:
                logger.warning(f"No handler registered for RPC method: {method}")
        except json.JSONDecodeError:
            logger.error("Failed to decode RPC payload as JSON.")
        except Exception as e:
            logger.error(f"Error handling RPC request: {e}")

    async def publish_telemetry(self, data: Dict[str, Any]) -> bool:
        """Publish telemetry data to ThingsBoard asynchronously."""
        if not self.connected or self._client_context is None:
            logger.warning("Cannot publish telemetry: MQTT not connected")
            return False

        try:
            payload = json.dumps(data)
            await self._client_context.publish(
                "v1/devices/me/telemetry",
                payload=payload,
                qos=self.qos
            )
            return True
        except aiomqtt.MqttError as e:
            logger.error(f"Failed to publish telemetry (MqttError): {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to publish telemetry (Unexpected): {e}")
            return False

    async def publish_attributes(self, attributes: Dict[str, Any]) -> bool:
        """Publish client-side attributes to ThingsBoard asynchronously."""
        if not self.connected or self._client_context is None:
            logger.warning("Cannot publish attributes: MQTT not connected")
            return False

        try:
            payload = json.dumps(attributes)
            await self._client_context.publish(
                "v1/devices/me/attributes",
                payload=payload,
                qos=self.qos
            )
            return True
        except Exception as e:
            logger.error(f"Failed to publish attributes: {e}")
            return False
