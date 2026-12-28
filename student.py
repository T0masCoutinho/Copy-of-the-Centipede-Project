import asyncio
import getpass
import json
import os
from collections import deque, defaultdict

import websockets


class CentipedeAgent:
    """Enhanced intelligent agent for playing Centipede"""
    
    def __init__(self):
        self.game_state = None
        self.map_info = None
        self.action_history = deque(maxlen=10)
        self.last_position = None
        self.shot_cooldown = 0
        self.COOLDOWN_FRAMES = 10
        self.home_row = None
        self.safe_zone_start = None

        
        # Enhanced tracking
        self.centipede_tracking = defaultdict(lambda: deque(maxlen=20))
        self.last_frame_centipedes = {}
        self.predicted_positions = {}
        self.danger_zones = set()
        self.shooting_lanes = set()
        self.frame_count = 0
        self.position_history = deque(maxlen=20)
        self.stuck_frames = 0
        self.STUCK_THRESHOLD = 10   

        self.flee_aligned_once = False  # separate from centipede logic
        self.has_descended_once = False  # Track if descended once when aligned
        
        # Strategy state
        self.current_strategy = "aggressive"  # aggressive, defensive, clearing
        self.target_column = None
        self.aggressive_mode = "normal"  # "stuck_targeting" ou "normal"
        self.has_descended_once = False  # Track if descended once when aligned
        #self.stuck_centipedes = set()
        
    def update_state(self, state):
        """Update internal game state with enhanced tracking"""
        self.game_state = state
        self.frame_count += 1
        
        if self.shot_cooldown > 0:
            self.shot_cooldown -= 1
        
        self.update_centipede_predictions()
        self.update_danger_zones()
        self.evaluate_strategy()
    
    def set_map_info(self, info):
        """Store map information"""
        self.map_info = info
        if info and "size" in info:
            height = info["size"][1]
            self.home_row = height - 1
            self.safe_zone_start = height - 5

    def get_stuck_centipedes(self):
        """Get list of stuck centipedes with their info"""
        
        for i, centipede in enumerate(self.get_centipedes()):
            if len(centipede["body"]) > 0:
                head_pos = tuple(centipede["body"][-1])
                centipede_id = centipede["name"]

                if head_pos in self.centipede_tracking[centipede_id]:
                    recent_positions = list(self.centipede_tracking[centipede_id])[-15:]
                    if len(recent_positions) >= 15:
                        x_range = max(p[0] for p in recent_positions) - min(p[0] for p in recent_positions)
                        y_range = max(p[1] for p in recent_positions) - min(p[1] for p in recent_positions)
                        if x_range <= 3 and y_range <= 2:
                            print(f"Centipede {centipede_id} is stuck at {head_pos}")
                            return centipede_id, head_pos
        return None
    def is_centipede_stuck(self, id = None):
        if id is None:
            for i, centipede in enumerate(self.get_centipedes()):
                
                if len(centipede["body"]) > 0:
                    head_pos = tuple(centipede["body"][-1])
                    centipede_id = centipede["name"]
                    if head_pos in self.centipede_tracking[centipede_id]:
                        recent_positions = list(self.centipede_tracking[centipede_id])[-15:]
                        if len(recent_positions) >= 10:
                            x_range = max(p[0] for p in recent_positions) - min(p[0] for p in recent_positions)
                            y_range = max(p[1] for p in recent_positions) - min(p[1] for p in recent_positions)
                            if x_range <= 3 and y_range <= 2:
                                #self.stuck_centipedes.add(centipede_id)
                                return True
        
        return False


    def get_bug_blaster_pos(self):
        """Get current bug blaster position"""
        if self.game_state and "bug_blaster" in self.game_state:
            return tuple(self.game_state["bug_blaster"]["pos"])
        return None
    
    def get_centipedes(self):
        """Get all active centipedes"""
        if self.game_state and "centipedes" in self.game_state:
            return self.game_state["centipedes"]
        
        return []
    
    def get_mushrooms(self):
        """Get all mushrooms"""
        if self.game_state and "mushrooms" in self.game_state:
            return [tuple(m["pos"]) for m in self.game_state["mushrooms"]]
        return []
    
    def get_blasts(self):
        """Get active blasts"""
        if self.game_state and "blasts" in self.game_state:
            return [tuple(b) for b in self.game_state["blasts"]]
        return []
    
    def get_flees(self):
        """Get active flees as a list of (x, y) tuples."""
        if not self.game_state:
            return []

        raw = self.game_state.get("flee")  # key is 'flee', not 'flees'
        if raw is None:
            return []

        flees = []

        # Case 1: single flee as a dict
        if isinstance(raw, dict):
            if raw.get("alive", True):
                flees.append(tuple(raw["pos"]))

        # Case 2: list of flees
        elif isinstance(raw, list):
            for f in raw:
                if isinstance(f, dict) and f.get("alive", True):
                    flees.append(tuple(f["pos"]))

        # Anything else: ignore
        return flees

    
    def get_spiders(self):
        """Get active spiders"""
        if self.game_state and "spiders" in self.game_state:
            return [tuple(s["pos"]) for s in self.game_state["spiders"]]
        return []
    
    def distance(self, pos1, pos2):
        """Manhattan distance"""
        return abs(pos1[0] - pos2[0]) + abs(pos1[1] - pos2[1])
    
    def update_centipede_predictions(self):
        """Predict centipede movements based on game logic"""
        self.predicted_positions = {}
        mushrooms = set(self.get_mushrooms())
        
        for i, centipede in enumerate(self.get_centipedes()):
            if not centipede["body"]:
                continue
            
            head = tuple(centipede["body"][-1])
            direction = centipede.get("direction", 1)  # 1=EAST, 3=WEST
            
            # Track this centipede
            centipede_id = centipede["name"]
            self.centipede_tracking[centipede_id].append(head)
            
            # Predict next 3-5 positions
            predicted = []
            current_pos = head
            current_dir = direction
            
            for step in range(5):
                # Calculate next position based on direction
                if current_dir == 1:  # EAST
                    next_pos = (current_pos[0] + 1, current_pos[1])
                elif current_dir == 3:  # WEST
                    next_pos = (current_pos[0] - 1, current_pos[1])
                else:
                    next_pos = current_pos
                
                # Check for collision or edge
                if (next_pos in mushrooms or 
                    next_pos[0] < 0 or next_pos[0] >= self.map_info["size"][0]):
                    # Will move down and reverse
                    next_pos = (current_pos[0], current_pos[1] + 1)
                    current_dir = 3 if current_dir == 1 else 1
                
                predicted.append(next_pos)
                current_pos = next_pos
            
            self.predicted_positions[centipede_id] = predicted
    
    def update_danger_zones(self):
        """Mark dangerous areas on the map"""
        self.danger_zones = set()
        player_pos = self.get_bug_blaster_pos()
        
        if not player_pos:
            return
        
        # Add centipede positions and predictions
        for centipede in self.get_centipedes():
            for segment in centipede["body"]:
                seg_pos = tuple(segment)
                # Mark 2x2 area around each segment as dangerous
                for dx in [-1, 0, 1]:
                    for dy in [-1, 0, 1]:
                        danger_pos = (seg_pos[0] + dx, seg_pos[1] + dy)
                        self.danger_zones.add(danger_pos)

        for sx, sy in self.get_spiders():
            for dx in [-1, 0, 1]:
                for dy in [-1, 0, 1]:
                    danger_pos = (sx + dx, sy + dy)
                    self.danger_zones.add((sx + dx, sy + dy))

        for fx, fy in self.get_flees():
            # mark path downward as dangerous
            for dy in range(0, 5):     # tune 5 if needed
                danger_pos = (fx, fy + dy)
                self.danger_zones.add((fx, fy + dy))

        # Add predicted positions
        for centipede_id, predictions in self.predicted_positions.items():
            for pred_pos in predictions[:3]:  # Next 3 moves
                for dx in [-1, 0, 1]:
                    danger_pos = (pred_pos[0] + dx, pred_pos[1])
                    self.danger_zones.add(danger_pos)

    
    def evaluate_strategy(self):
        """Determine current strategy based on game state"""
        player_pos = self.get_bug_blaster_pos()
        if not player_pos:
            return
        
        centipedes = self.get_centipedes()
        
        # Check immediate danger
        min_threat_dist = float('inf')
        for centipede in centipedes:
            for segment in centipede["body"]:
                seg_pos = tuple(segment)
                dist = self.distance(player_pos, seg_pos)
                if seg_pos[1] >= player_pos[1] - 2:  # Below or near us
                    min_threat_dist = min(min_threat_dist, dist)


        print(f"Centipede stuck: {self.is_centipede_stuck()}")
        if min_threat_dist <= 5:
            self.current_strategy = "defensive"
        elif self.is_centipede_stuck():
            self.current_strategy = "aggressive"
            self.aggressive_mode = "stuck_targeting"
        else:
            self.current_strategy = "aggressive"
            self.aggressive_mode = "normal"
            self.target_column = None
    
    def find_best_target(self, player_pos):
        targets = []
        mushrooms = set(self.get_mushrooms())

        # --- 1) FIRST: collect valid flee targets ---
        flee_targets = []
        for flee_pos in self.get_flees():
            fx, fy = flee_pos

            if fy > player_pos[1] + 2:
                continue

            #vertical_gap = (player_pos[1] - 1) - fy
            #if vertical_gap < 0:
            #    continue
            #if vertical_gap % 2 != 0:
            #    continue

            # column clear?
            path_clear = True
            for y in range(fy + 1, player_pos[1]):
                if (fx, y) in mushrooms:
                    path_clear = False
                    break

            score = 10000 - self.distance(player_pos, flee_pos) * 2  # HUGE base so flees win
            if path_clear:
                score += 50

            flee_targets.append({
                'pos': flee_pos,
                'score': score,
                'is_head': False,
                'path_clear': path_clear,
                'centipede_id': 'flee'
            })

        if flee_targets:
            flee_targets.sort(key=lambda x: x['score'], reverse=True)
            return flee_targets   # ← short-circuit: if there’s any flee, ignore centipedes

        # --- 2) Otherwise: fall back to normal centipede logic ---
        for i, centipede in enumerate(self.get_centipedes()):
            if not centipede["body"]:
                continue

            centipede_id = centipede["name"]

            for j, segment in enumerate(centipede["body"]):
                seg_pos = tuple(segment)

                if seg_pos[1] >= player_pos[1]:
                    continue

                score = 0
                score += (100 - seg_pos[1]) * 2

                if j == len(centipede["body"]) - 1:
                    score += 150

                if seg_pos[0] == player_pos[0]:
                    score += 200

                path_clear = True
                for y in range(seg_pos[1] + 1, player_pos[1]):
                    if (seg_pos[0], y) in mushrooms:
                        path_clear = False
                        break

                if path_clear:
                    score += 100
                else:
                    score -= 50

                score -= abs(seg_pos[0] - player_pos[0]) * 3

                if self.is_centipede_stuck():
                    score += 1000

                if centipede_id in self.predicted_positions:
                    if seg_pos in self.predicted_positions[centipede_id][:2]:
                        score += 50

                # if there's only one centipede left with one segment, stop killing it all together
                if (len(self.get_centipedes()) <= 2 and 
                    len(centipede["body"]) == 1):
                    score -= 20000

                targets.append({
                    'pos': seg_pos,
                    'score': score,
                    'is_head': j == len(centipede["body"]) - 1,
                    'path_clear': path_clear,
                    'centipede_id': centipede_id
                })

        targets.sort(key=lambda x: x['score'], reverse=True)
        return targets

    
    def find_safe_move(self, player_pos, prefer_direction=None):
        """Find safest move with enhanced safety checking"""
        if not self.map_info:
            return None
        
        width, height = self.map_info["size"]
        mushrooms = set(self.get_mushrooms())
        
        moves = {
            "a": (player_pos[0] - 1, player_pos[1]),
            "d": (player_pos[0] + 1, player_pos[1]),
            "w": (player_pos[0], player_pos[1] - 1),
            "s": (player_pos[0], player_pos[1] + 1)
        }
        
        safe_moves = []
        for key, new_pos in moves.items():
            # Boundary check
            if not (0 <= new_pos[0] < width and 0 <= new_pos[1] < height):
                continue
            
            # Mushroom check
            if new_pos in mushrooms:
                continue
            
            # Danger zone check
            if new_pos in self.danger_zones:
                continue
            
            # Calculate safety score
            safety_score = 100
            
            # Distance to nearest threat
            min_dist = float('inf')
            for centipede in self.get_centipedes():
                for segment in centipede["body"]:
                    seg_pos = tuple(segment)
                    dist = self.distance(new_pos, seg_pos)
                    min_dist = min(min_dist, dist)
            
            safety_score += min_dist * 10
            
            # Prefer staying in safe zone
            if new_pos[1] >= self.safe_zone_start:
                safety_score += 50
            
            # Prefer direction if specified
            if prefer_direction and key == prefer_direction:
                safety_score += 100
            
            # Prefer moving toward center
            center_x = width // 2
            if abs(new_pos[0] - center_x) < abs(player_pos[0] - center_x):
                safety_score += 20
            
            safe_moves.append((key, new_pos, safety_score))
        
        safe_moves.sort(key=lambda x: x[2], reverse=True)
        return safe_moves[0][0] if safe_moves else None
    
    def should_clear_mushroom(self, player_pos):
        """Decide if we should clear a mushroom blocking our shots"""
        mushrooms = self.get_mushrooms()
        
        # Find mushrooms directly above us
        column_mushrooms = [m for m in mushrooms if m[0] == player_pos[0] and m[1] < player_pos[1]]
        
        if column_mushrooms:
            # Check if clearing would help
            centipedes = self.get_centipedes()
            targets_behind = 0
            
            for centipede in centipedes:
                for segment in centipede["body"]:
                    seg_pos = tuple(segment)
                    if seg_pos[0] == player_pos[0] and seg_pos[1] < player_pos[1]:
                        targets_behind += 1
            
            if targets_behind > 0:
                return min(column_mushrooms, key=lambda m: m[1])
        
        return None
    #logica para corrigir bug morrer ultima fila
    def evade_bottom_row_snake(self, player_pos):

        if not self.map_info:
            return None

        width, height = self.map_info["size"]
        mushrooms = set(self.get_mushrooms())

        x, y = player_pos
        bottom_row = height - 1

        # apenas caso da ultima fila, caso contrario manter os antigos
        if y != bottom_row:
            return None

        # todos os segmentos de cobra
        centipede_segments = {
            tuple(seg)
            for c in self.get_centipedes()
            for seg in c["body"]
        }

        # segmentos na mesma linha que nós
        same_row = [seg for seg in centipede_segments if seg[1] == y]
        if not same_row:
            return None

        # distância ao segmento mais próximo na mesma linha
        min_dist = min(abs(seg[0] - x) for seg in same_row)
        # só reagimos se estiver razoavelmente perto
        if min_dist > 4:
            return None

        left_segments = [seg for seg in same_row if seg[0] < x]
        right_segments = [seg for seg in same_row if seg[0] > x]

        nearest_left = max(left_segments, key=lambda p: p[0]) if left_segments else None
        nearest_right = min(right_segments, key=lambda p: p[0]) if right_segments else None

        # estamos em sandwich?
        sandwiched = (
            nearest_left is not None and
            nearest_right is not None and
            nearest_left[0] < x < nearest_right[0] and
            abs(nearest_left[0] - x) <= 4 and
            abs(nearest_right[0] - x) <= 4
        )

        up_pos = (x, y - 1)

        def column_is_good(col, ignore_danger=False):
            """coluna onde podemos subir: célula em baixo e em cima livres."""
            if not (0 <= col < width):
                return False
            below = (col, y)
            above = (col, y - 1)
            if below in mushrooms or below in centipede_segments:
                return False
            if above in mushrooms or above in centipede_segments:
                return False
            if not ignore_danger and above in self.danger_zones:
                return False
            return True

        # 1) se já estamos numa coluna boa, subir
        if column_is_good(x, ignore_danger=False):
            return "w"

        # 2) se estivermos em sandwich, aceitar mais risco para subir
        if sandwiched and column_is_good(x, ignore_danger=True):
            return "w"

        # 3) procurar coluna próxima onde possamos subir (o "lane" de fuga)
        best_dx = None
        best_dist = None
        SEARCH_RADIUS = 6   # quantas colunas para cada lado vamos procurar

        for dx in range(-SEARCH_RADIUS, SEARCH_RADIUS + 1):
            col = x + dx
            if column_is_good(col, ignore_danger=False):
                dist = abs(dx)
                if best_dist is None or dist < best_dist:
                    best_dist = dist
                    best_dx = dx

        # se encontrámos uma coluna com "buraco" acima, mover na direção dela
        if best_dx is not None and best_dx != 0:
            step = 1 if best_dx > 0 else -1
            new = (x + step, y)
            if (
                0 <= new[0] < width and
                new not in mushrooms and
                new not in centipede_segments and
                new not in self.danger_zones
            ):
                return "d" if step > 0 else "a"

        # 4) fallback: fugir do segmento mais próximo (lógica antiga)
        nearest = min(same_row, key=lambda p: abs(p[0] - x))
        dx = nearest[0] - x
        if dx < 0:
            new = (x + 1, y)
            if (
                new[0] < width and
                new not in mushrooms and
                new not in centipede_segments and
                new not in self.danger_zones
            ):
                return "d"
        elif dx > 0:
            new = (x - 1, y)
            if (
                new[0] >= 0 and
                new not in mushrooms and
                new not in centipede_segments and
                new not in self.danger_zones
            ):
                return "a"
        # se nada disto funcionar, deixamos o resto da lógica decidir
        return None
    
    def is_horizontally_trapped(self, player_pos):
        """Check if blaster is trapped between mushrooms horizontally"""
        if not self.map_info:
            return (False, False)

        width, height = self.map_info["size"]
        mushrooms = set(self.get_mushrooms())

        x, y = player_pos

        # Check for walls/mushrooms blocking left (within a limited scan distance)
        left_blocked = False
        for check_x in range(x - 1, max(-1, x - 6), -1):
            check_pos = (check_x, y)
            if check_pos in mushrooms:
                left_blocked = True
                break

        # Check for walls/mushrooms blocking right (within a limited scan distance)
        right_blocked = False
        for check_x in range(x + 1, min(width, x + 6)):
            check_pos = (check_x, y)
            if check_pos in mushrooms:
                right_blocked = True
                break

        return (left_blocked, right_blocked)
    
    def escape_horizontal_trap(self, player_pos):
        """Try to escape horizontal trap by moving vertically"""
        if not self.map_info:
            return None
        
        width, height = self.map_info["size"]
        mushrooms = set(self.get_mushrooms())
        
        left_blocked, right_blocked = self.is_horizontally_trapped(player_pos)

        # If neither side is blocked, we're not horizontally trapped
        if not (left_blocked or right_blocked):
            return None

        x, y = player_pos

        # If only left is blocked, try to move right
        if left_blocked and not right_blocked:
            print("Left blocked")
            new = (x + 1, y)
            if (0 <= new[0] < width) and new not in mushrooms and new not in self.danger_zones:
                return "s"

        # If only right is blocked, try to move left
        if right_blocked and not left_blocked:
            print("Right blocked")
            new = (x - 1, y)
            if (0 <= new[0] < width) and new not in mushrooms and new not in self.danger_zones:
                return "s"

        # If both sides are blocked (true horizontal cage), try vertical escapes
        if left_blocked and right_blocked:
            print("Both sides blocked")
            # Try moving down first (towards safe zone)
            if player_pos[1] + 1 < height:
                down_pos = (player_pos[0], player_pos[1] + 1)
                if down_pos not in mushrooms and down_pos not in self.danger_zones:
                    return "s"

            # Try moving up (towards centipedes, but escapes the trap)
            if player_pos[1] - 1 >= 0:
                up_pos = (player_pos[0], player_pos[1] - 1)
                if up_pos not in mushrooms and up_pos not in self.danger_zones:
                    return "w"
        
        return None


    def update_stuck_state(self, player_pos):
        """Atualiza o estado de estar preso com base nas posições recentes"""
        self.position_history.append(player_pos)

        # Só avaliamos quando o histórico está cheio
        if len(self.position_history) == self.position_history.maxlen:
            unique_positions = set(self.position_history)

            # Se só andámos entre 1–2 posições, consideramos 'preso'
            if len(unique_positions) <= 2:
                self.stuck_frames += 1
            else:
                self.stuck_frames = 0

    #calcula quantos blocos livres temos a nossa volta
    def compute_reachable_area(self, start):
        if not self.map_info:
            return 999  # fail-safe
        
        width, height = self.map_info["size"]
        mushrooms = set(self.get_mushrooms())
        centipedes = {
            tuple(seg)
            for c in self.get_centipedes()
            for seg in c["body"]
        }

        visited = set()
        queue = [start]

        limit = 15  # we don't need full BFS, just enough to detect if we're trapped

        while queue and len(visited) < limit:
            x, y = queue.pop(0)

            if (x, y) in visited:
                continue
            visited.add((x, y))

            for dx, dy in [(1,0), (-1,0), (0,1), (0,-1)]:
                nx, ny = x + dx, y + dy

                if not (0 <= nx < width and 0 <= ny < height):
                    continue
                if (nx, ny) in mushrooms:
                    continue
                if (nx, ny) in centipedes:
                    continue

                queue.append((nx, ny))

        return len(visited)

    #quando a area a nossa volta é pequena disparar pra partir o que estiver a bloquear
    def break_out_if_trapped(self, player_pos):
        area = self.compute_reachable_area(player_pos)

        # Not trapped
        if area > 5:
            return None

        # Find mushrooms around us that block expansion
        mushrooms = set(self.get_mushrooms())
        x, y = player_pos

        neighbors = [
            (x, y-1), (x, y+1),
            (x-1, y), (x+1, y)
        ]

        blocking = [pos for pos in neighbors if pos in mushrooms]

        if not blocking:
            return None

        # Prioritize mushroom above (helps shooting centipedes)
        target = None
        for m in blocking:
            if m[0] == x and m[1] < y:
                target = m
                break

        if target is None:
            target = blocking[0]

        if self.shot_cooldown == 0:
            self.shot_cooldown = self.COOLDOWN_FRAMES
            return "A"

        return None

    def break_mushroom_cage(self, player_pos):
        # se ainda nao estiver preso, ignorar
        if self.stuck_frames < self.STUCK_THRESHOLD:
            return None

        # quando stuck_frames é grande, delegamos para o detector BFS
        return self.break_out_if_trapped(player_pos)


    def decide_action(self):

        #print("DEBUG FLEES:", self.game_state.keys(), self.get_flees())
        if self.pending_move:
            move = self.pending_move
            self.pending_move = None
            return move

        """Main decision logic with enhanced strategy"""
        player_pos = self.get_bug_blaster_pos()
        
        if not player_pos or not self.map_info:
            return ""
        
        width, height = self.map_info["size"]
        # atualizar estado de estar preso
        self.update_stuck_state(player_pos)
        # caso especial utlima fila + sandwich
        bottom_row_escape = self.evade_bottom_row_snake(player_pos)
        if bottom_row_escape:
            return bottom_row_escape
        
        
        # EMERGENCY: Immediate threat
        for centipede in self.get_centipedes():
            for segment in centipede["body"]:
                seg_pos = tuple(segment)
                if self.distance(player_pos, seg_pos) <= 3 and seg_pos[1] >= player_pos[1] - 1:
                    # ESCAPE!
                    print("EMERGENCY: Immediate threat detected!")
                    safe_move = self.find_safe_move(player_pos)
                    print("safe moove found imediate threat")
                    if safe_move:
                        return safe_move
                    # Desperate: shoot anyway
                    if self.shot_cooldown == 0:
                        self.shot_cooldown = self.COOLDOWN_FRAMES
                        print("shooting imediate threat desperate")
                        return "A"
        for fx, fy in self.get_flees():
            if self.distance(player_pos, (fx, fy)) <=3:
                self.flee_aligned_once = False
                safe_move = self.find_safe_move(player_pos)

                if safe_move:
                    return safe_move
                # Desperate: shoot anyway
                if self.shot_cooldown == 0:
                    self.shot_cooldown = self.COOLDOWN_FRAMES
                    print("flee desesperada")
                    return "A"
        
        # STRATEGY: Defensive
        if self.current_strategy == "defensive":
            # Return to safe zone
            if player_pos[1] < self.safe_zone_start:
                safe_move = self.find_safe_move(player_pos, prefer_direction="s")
                if safe_move:
                    print("defensivo")
                    return safe_move
        # avaliar se esta preso 
        cage_action = self.break_mushroom_cage(player_pos)
        if cage_action:
            print("estou preso")
            return cage_action
        
        
        
        # Force move down (avoid repeatedly hitting mushrooms)
        left_blocked, right_blocked = self.is_horizontally_trapped(player_pos)
        # If both sides blocked (trapped) or one side is blocked and the other is unsafe, try to escape
        if left_blocked or right_blocked:
            print("estou preso")
            escape_move = self.escape_horizontal_trap(player_pos)
            if escape_move:
                print("estou preso, a tentar fugir")
                return escape_move


        # STRATEGY: Aggressive shooting
        if self.current_strategy == "aggressive" and self.aggressive_mode == "normal":

            targets = self.find_best_target(player_pos)
            if targets:
                best_target = targets[0]
                target_pos = best_target['pos']

                # target fleas
                if best_target['centipede_id'] == 'flee':
                    print("FLEE detected, prioritizing flee logic")
                    fx, fy = target_pos

                    # If we are NOT in the flee column, reset the "aligned" flag
                    if fx != player_pos[0]:
                        self.flee_aligned_once = False

                        # Move horizontally towards the flee (no fancy safe_move, just go)
                        if fx > player_pos[0]:
                            return "d"
                        else:
                            return "a"

                    # fx == player_pos[0] -> we are aligned with the flee

                    # First time aligned: send 's' once to cancel horizontal movement
                    if not self.flee_aligned_once:
                        print("FLEE: aligned, descending once to stop horizontal")
                        self.flee_aligned_once = True
                        return "s"

                    # Already aligned and descended: just shoot whenever possible
                    if self.shot_cooldown == 0 and (abs(player_pos[1] - fy)%2 == 0):
                        print("FLEE: shooting!")
                        self.shot_cooldown = self.COOLDOWN_FRAMES
                        return "A"

                    # If cooldown not ready, do nothing special and let rest of logic handle it
                    # (or just stay still)
                    return ""


                # Are we aligned?
                if target_pos[0] == player_pos[0] and not self.has_descended_once:
                    # First time aligned, descend once
                    print("Descended once when aligned")
                    self.has_descended_once = True
                    return "s"
                elif target_pos[0] == player_pos[0] and self.has_descended_once:
                    
                    # YES! Shoot if we can
                    if self.shot_cooldown == 0 and best_target['path_clear']:
                        self.shot_cooldown = self.COOLDOWN_FRAMES
                        return "A"
                    elif self.shot_cooldown == 0 and not best_target['path_clear']:
                        # Clear the mushroom
                        mushroom_to_clear = self.should_clear_mushroom(player_pos)
                        if mushroom_to_clear:
                            self.shot_cooldown = self.COOLDOWN_FRAMES
                            return "A"
                else:
                    self.has_descended_once = False  # Reset since we're not aligned
                    distance_to_target = abs(target_pos[0] - player_pos[0])
                    if distance_to_target <= 40:        # used to be 8, changed it to 10 so it wont sit idle
                        if target_pos[0] > player_pos[0]:
                            move = self.find_safe_move(player_pos, prefer_direction="d")
                            if move:
                                return move
                        else:
                            move = self.find_safe_move(player_pos, prefer_direction="a")
                            if move:
                                return move
                    

        if self.current_strategy == "aggressive" and self.aggressive_mode == "stuck_targeting":

            self.target_column = None
            if self.target_column is None and self.is_centipede_stuck() :
                self.target_column = self.get_stuck_centipedes()[1]
                print(f"Centipede stuck: {self.is_centipede_stuck()}")
                print(f"New stuck centipede target at {self.target_column}")
                   
            print(f"Targeting stuck centipede at {self.target_column}")
        
            target_pos = self.target_column
            best_target = self.target_column
            
            
            # Are we aligned?
            if target_pos[0] == player_pos[0] and not self.has_descended_once:
                # First time aligned, descend once
                print("Descended once when aligned")
                self.has_descended_once = True
                return "s"
                
            elif target_pos[0] == player_pos[0] and self.has_descended_once :

                # YES! Shoot if we can
                if self.shot_cooldown == 0 :
                    self.shot_cooldown = self.COOLDOWN_FRAMES
                    return "A"
               
            else:
                self.has_descended_once = False  # Reset since we're not aligned
                distance_to_target = abs(target_pos[0] - player_pos[0])
                
                if distance_to_target <= 40:       
                    if target_pos[0] > player_pos[0]:
                        move = self.find_safe_move(player_pos, prefer_direction="d")
                        if move:
                            return move
                    else:
                        move = self.find_safe_move(player_pos, prefer_direction="a")
                        if move:
                            return move
        #lidar com estarmos presos
        action = self.break_out_if_trapped(player_pos)
        if action:
            return action


        # MAINTENANCE: Center horizontally
        center_x = width // 2
        if abs(player_pos[0] - center_x) > 3:
            print("manutencao")
            prefer = "d" if center_x > player_pos[0] else "a"
            safe_move = self.find_safe_move(player_pos, prefer_direction=prefer)
            if safe_move:
                print("manutencao safe")
                return safe_move

        # DEFAULT: Stay safe
        safe_move = self.find_safe_move(player_pos)
        print("existencia")
        if safe_move:
            print("existencia segura")
            return safe_move

        return ""

async def agent_loop(server_address="localhost:8000", agent_name="student"):
    """Main agent loop"""
    agent = CentipedeAgent()
    
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))
        
        while True:
            try:
                state = json.loads(await websocket.recv())
                
                # Initial game info
                if "size" in state and "map" in state:
                    agent.set_map_info(state)
                    print(f"Game started - Map: {state['size']}, FPS: {state.get('fps', 10)}")
                    continue
                
                # Regular game state
                agent.update_state(state)
                action = agent.decide_action()
                
                if action:
                    await websocket.send(json.dumps({"cmd": "key", "key": action}))
                
                # Periodic logging
                if state.get("step", 0) % 50 == 0:
                    score = state.get('score', 0)
                    step = state.get('step', 0)
                    centipedes = len(agent.get_centipedes())
                    strategy = agent.current_strategy
                    print(f"[{step}] Score: {score} | Centipedes: {centipedes} | Strategy: {strategy} | agressive_mode: {agent.aggressive_mode} | flees: {len(agent.get_flees())}")
                
            except websockets.exceptions.ConnectionClosedOK:
                print("Server disconnected")
                return
            except Exception as e:
                print(f"Error: {e}")
                import traceback
                traceback.print_exc()


if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    SERVER = os.environ.get("SERVER", "localhost")
    PORT = os.environ.get("PORT", "8000")
    NAME = os.environ.get("NAME", getpass.getuser())
    
    loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))