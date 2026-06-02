"""
Distance Vector Routing - Harvard CS145 Project 2
Implements the Bellman-Ford distributed routing algorithm.
"""

import json
from packet import Packet
from router import Router

INFINITY = 16  # Max cost to handle count-to-infinity problem


class DVrouter(Router):
    """Distance-Vector Router.

    Mỗi router duy trì:
    - distance_vector: dict {dest -> cost}  (chi phí tới đích)
    - forwarding_table: dict {dest -> port} (cổng ra để tới đích)
    - neighbor_dvs: dict {neighbor_addr -> {dest -> cost}} (DV nhận từ hàng xóm)
    - neighbors: dict {port -> (neighbor_addr, link_cost)}
    """

    def __init__(self, addr, heartbeat_time):
        super().__init__(addr, heartbeat_time)
        self.heartbeat_time = heartbeat_time
        self.last_heartbeat = 0  # Thời điểm gửi heartbeat cuối

        # Distance vector của chính router này: {dest -> cost}
        self.distance_vector = {self.addr: 0}

        # Bảng chuyển tiếp: {dest -> port}
        self.forwarding_table = {}

        # DV của các hàng xóm: {neighbor_addr -> {dest -> cost}}
        self.neighbor_dvs = {}

        # Thông tin hàng xóm trực tiếp: {port -> (neighbor_addr, link_cost)}
        self.neighbors = {}

    # ------------------------------------------------------------------
    # Gửi DV của mình ra tất cả các cổng
    # ------------------------------------------------------------------
    def _broadcast_dv(self):
        """Broadcast distance vector của mình tới tất cả hàng xóm."""
        content = json.dumps(self.distance_vector)
        for port, (neighbor_addr, _) in self.neighbors.items():
            pkt = Packet(Packet.ROUTING, self.addr, neighbor_addr, content)
            self.send(port, pkt)

    # ------------------------------------------------------------------
    # Tính lại distance vector từ đầu (Bellman-Ford)
    # ------------------------------------------------------------------
    def _recompute(self):
        """Tính lại DV và bảng chuyển tiếp. Trả về True nếu có thay đổi."""
        new_dv = {self.addr: 0}
        new_ft = {}

        for port, (neighbor_addr, link_cost) in self.neighbors.items():
            # Tới chính hàng xóm đó
            cost_to_neighbor = link_cost
            if cost_to_neighbor < new_dv.get(neighbor_addr, INFINITY):
                new_dv[neighbor_addr] = cost_to_neighbor
                new_ft[neighbor_addr] = port

            # Qua hàng xóm tới các đích khác
            if neighbor_addr in self.neighbor_dvs:
                for dest, dest_cost in self.neighbor_dvs[neighbor_addr].items():
                    total = link_cost + dest_cost
                    if total >= INFINITY:
                        total = INFINITY
                    if total < new_dv.get(dest, INFINITY):
                        new_dv[dest] = total
                        new_ft[dest] = port

        changed = (new_dv != self.distance_vector)
        self.distance_vector = new_dv
        self.forwarding_table = new_ft
        return changed

    # ------------------------------------------------------------------
    # Xử lý packet đến
    # ------------------------------------------------------------------
    def handle_packet(self, port, packet):
        """Xử lý packet nhận được trên cổng `port`."""
        if packet.is_routing:
            # Đây là bản tin DV từ hàng xóm
            neighbor_dv = json.loads(packet.content)
            src = packet.src_addr

            if self.neighbor_dvs.get(src) != neighbor_dv:
                self.neighbor_dvs[src] = neighbor_dv
                changed = self._recompute()
                if changed:
                    self._broadcast_dv()
            else:
                # DV không thay đổi, cập nhật nhưng không broadcast
                self.neighbor_dvs[src] = neighbor_dv

        elif packet.is_traceroute:
            # Gói traceroute: chuyển tiếp theo bảng định tuyến
            dst = packet.dst_addr
            if dst in self.forwarding_table:
                self.send(self.forwarding_table[dst], packet)

    # ------------------------------------------------------------------
    # Xử lý link mới được thêm vào
    # ------------------------------------------------------------------
    def handle_new_link(self, port, endpoint, cost):
        """Thêm link mới: cổng `port` nối tới `endpoint` với chi phí `cost`."""
        self.neighbors[port] = (endpoint, cost)
        # Khởi tạo DV của hàng xóm mới nếu chưa có
        if endpoint not in self.neighbor_dvs:
            self.neighbor_dvs[endpoint] = {}
        changed = self._recompute()
        self._broadcast_dv()

    # ------------------------------------------------------------------
    # Xử lý link bị xóa
    # ------------------------------------------------------------------
    def handle_remove_link(self, port):
        """Xóa link trên cổng `port`."""
        if port in self.neighbors:
            neighbor_addr, _ = self.neighbors.pop(port)
            # Xóa DV của hàng xóm đó
            if neighbor_addr in self.neighbor_dvs:
                del self.neighbor_dvs[neighbor_addr]
            self._recompute()
            self._broadcast_dv()

    # ------------------------------------------------------------------
    # Heartbeat định kỳ
    # ------------------------------------------------------------------
    def handle_time(self, time_ms):
        """Gửi DV định kỳ mỗi heartbeat_time ms."""
        if time_ms - self.last_heartbeat >= self.heartbeat_time:
            self.last_heartbeat = time_ms
            self._broadcast_dv()

    def __repr__(self):
        lines = [f"DVrouter(addr={self.addr})"]
        lines.append("  Distance Vector:")
        for dest, cost in sorted(self.distance_vector.items()):
            port = self.forwarding_table.get(dest, "-")
            lines.append(f"    {dest}: cost={cost}, port={port}")
        return "\n".join(lines)
