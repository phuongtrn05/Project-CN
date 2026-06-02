"""
Link State Routing - Harvard CS145 Project 2
Implements flooding of link state advertisements + Dijkstra shortest path.
"""

import json
import heapq
from packet import Packet
from router import Router

INFINITY = float('inf')


class LSrouter(Router):
    def __init__(self, addr, heartbeat_time):
        super().__init__(addr, heartbeat_time)
        self.heartbeat_time = heartbeat_time
        self.last_heartbeat = 0
        
        self.neighbors = {}  # {port -> (neighbor_addr, cost)}
        self.link_states = {}  # {router_addr -> {neighbor_addr -> cost}}
        self.seq_nums = {}  # {router_addr -> seq_num}
        self.seq = 0
        self.forwarding_table = {}  # {dest_addr -> port}

    def _my_lsa(self):
        """Tạo LSA (danh sách hàng xóm và chi phí) của chính router này."""
        return {n_addr: cost for _, (n_addr, cost) in self.neighbors.items()}

    def _broadcast_lsa(self):
        """Flood LSA của mình tới tất cả các cổng."""
        self.seq += 1
        lsa_data = {
            "src": self.addr,
            "seq": self.seq,
            "links": self._my_lsa()
        }
        content = json.dumps(lsa_data)
        
        # Cập nhật thông tin cho chính mình trước
        self.link_states[self.addr] = lsa_data["links"]
        self.seq_nums[self.addr] = self.seq
        
        # Gửi ra tất cả hàng xóm
        for port, (n_addr, _) in self.neighbors.items():
            pkt = Packet(Packet.ROUTING, self.addr, n_addr, content)
            self.send(port, pkt)

    def _update_forwarding_table(self):
        """Chạy Dijkstra và cập nhật lại bảng chuyển tiếp."""
        # 1. Khởi tạo Dijkstra
        dist = {self.addr: 0}
        prev = {self.addr: None}
        pq = [(0, self.addr)]

        # 2. Vòng lặp Dijkstra tìm đường đi ngắn nhất
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, INFINITY):
                continue
            
            neighbors_of_u = self.link_states.get(u, {})
            for v, w in neighbors_of_u.items():
                new_dist = d + w
                if new_dist < dist.get(v, INFINITY):
                    dist[v] = new_dist
                    prev[v] = u
                    heapq.heappush(pq, (new_dist, v))

        # 3. Tính toán next_hop và map vào port
        new_ft = {}
        addr_to_port = {n_addr: port for port, (n_addr, _) in self.neighbors.items()}

        for dest in dist:
            if dest == self.addr:
                continue
            
            # Truy ngược path về node ngay sát self.addr
            curr = dest
            path_found = True
            while prev.get(curr) != self.addr:
                if prev.get(curr) is None:
                    path_found = False
                    break
                curr = prev[curr]
            
            if path_found and curr in addr_to_port:
                new_ft[dest] = addr_to_port[curr]

        self.forwarding_table = new_ft

    def handle_packet(self, port, packet):
        if packet.is_routing:
            try:
                lsa_data = json.loads(packet.content)
                src = lsa_data["src"]
                seq = lsa_data["seq"]
                links = lsa_data["links"]
            except Exception:
                return

            # Kiểm tra Sequence Number để tránh loop/lsa cũ
            if seq <= self.seq_nums.get(src, -1):
                return

            # Lưu lại LSA
            self.seq_nums[src] = seq
            self.link_states[src] = links
            self._update_forwarding_table()

            # Flooding: Gửi tiếp LSA này ra các cổng khác (trừ cổng nhận)
            content = packet.content
            for p, (n_addr, _) in self.neighbors.items():
                if p != port:
                    pkt = Packet(Packet.ROUTING, self.addr, n_addr, content)
                    self.send(p, pkt)

        elif packet.is_traceroute:
            dst = packet.dst_addr
            if dst in self.forwarding_table:
                self.send(self.forwarding_table[dst], packet)

    def handle_new_link(self, port, endpoint, cost):
        self.neighbors[port] = (endpoint, cost)
        self.link_states[self.addr] = self._my_lsa()
        self._update_forwarding_table()
        self._broadcast_lsa()

    def handle_remove_link(self, port):
        if port in self.neighbors:
            self.neighbors.pop(port)
            self.link_states[self.addr] = self._my_lsa()
            self._update_forwarding_table()
            self._broadcast_lsa()

    def handle_time(self, time_ms):
        if time_ms - self.last_heartbeat >= self.heartbeat_time:
            self.last_heartbeat = time_ms
            self._broadcast_lsa()