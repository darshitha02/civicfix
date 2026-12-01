from fastapi import WebSocket, WebSocketDisconnect


class ComplaintSocketManager:
    def __init__(self) -> None:
        self.connections: dict[WebSocket, tuple[int, str]] = {}

    async def connect(self, socket: WebSocket, user_id: int, role: str) -> None:
        await socket.accept(subprotocol="civicfix")
        self.connections[socket] = (user_id, role)

    def disconnect(self, socket: WebSocket) -> None:
        self.connections.pop(socket, None)

    async def publish(
        self,
        complaint_id: int,
        citizen_id: int,
        assigned_staff_id: int | None = None,
    ) -> None:
        event = {"type": "complaint.updated", "complaint_id": complaint_id}
        for socket, (user_id, role) in list(self.connections.items()):
            if (
                role == "ADMIN"
                or user_id == citizen_id
                or user_id == assigned_staff_id
            ):
                try:
                    await socket.send_json(event)
                except (RuntimeError, OSError, WebSocketDisconnect):
                    self.disconnect(socket)


complaint_sockets = ComplaintSocketManager()
