import streamlit as st
import pandas as pd
import random
import math
import time
import os
from dataclasses import dataclass
from typing import Dict, List

# ==========================================
# 1. SETUP PAGE CONFIG & CUSTOM CSS
# ==========================================
st.set_page_config(
    page_title="eSports Tournament Simulator",
    page_icon="🏆",
    layout="wide"
)

st.markdown("""
    <style>
    /* CSS Thẻ Tuyển Thủ */
    .player-card {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 2px solid #f59e0b;
        border-radius: 10px;
        padding: 8px;
        text-align: center;
        color: white;
        box-shadow: 0 4px 12px rgba(245, 158, 11, 0.15);
        transition: transform 0.2s, box-shadow 0.2s;
        margin-bottom: 10px;
    }
    .player-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 6px 18px rgba(245, 158, 11, 0.35);
    }
    .player-avatar {
        width: 100%;
        height: 105px;
        object-fit: cover;
        border-radius: 6px;
        border: 1px solid #334155;
        background-color: #1e293b;
        margin-bottom: 6px;
    }
    .player-name {
        font-size: 14px;
        font-weight: bold;
        color: #fbbf24;
        margin-bottom: 2px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .player-sub {
        font-size: 11px;
        color: #94a3b8;
        margin-bottom: 6px;
    }
    .stat-badge {
        display: inline-block;
        background: #334155;
        padding: 2px 4px;
        border-radius: 4px;
        font-size: 9px;
        margin: 1px;
    }

    /* Hiệu ứng Fade-in cho Live Match Feed */
    @keyframes fadeIn {
        0% { opacity: 0; transform: translateY(4px); }
        100% { opacity: 1; transform: translateY(0); }
    }
    div[data-testid="stNotification"] {
        animation: fadeIn 0.5s ease-in-out forwards;
    }
    </style>
""", unsafe_allow_html=True)

# ==========================================
# 2. DATA STRUCTURES & ENGINE
# ==========================================

@dataclass
class PlayerStats:
    name: str; role: str; year: str; team_origin: str
    MEC: int; LAN: int; MAC: int; VIS: int; TF: int
    POS: int; CLU: int; SMI: int; COM: int; AGG: int
    image_url: str = ""

    def calculate_power(self, phase: str) -> float:
        if phase == "EARLY":
            weights = {'LAN': 0.30, 'MEC': 0.20, 'AGG': 0.15, 'SMI': 0.15, 'MAC': 0.10, 'VIS': 0.10}
        elif phase == "MID":
            weights = {'MAC': 0.25, 'VIS': 0.20, 'COM': 0.15, 'TF': 0.15, 'MEC': 0.15, 'POS': 0.10}
        else:
            weights = {'TF': 0.30, 'CLU': 0.25, 'POS': 0.20, 'MEC': 0.15, 'COM': 0.10}
        
        return sum(getattr(self, stat) * weight for stat, weight in weights.items()) * random.uniform(0.97, 1.03)

@dataclass
class Team:
    name: str
    players: Dict[str, PlayerStats]
    gold: int = 25000
    kills: int = 0
    towers: int = 0
    dragons: int = 0
    barons: int = 0

    def get_phase_power(self, phase: str) -> float:
        return sum(p.calculate_power(phase) for p in self.players.values())

    def get_stat_avg(self, stat_name: str) -> float:
        return sum(getattr(p, stat_name) for p in self.players.values()) / max(1, len(self.players))

class StreamlitMatchSimulator:
    def __init__(self, team_blue: Team, team_red: Team):
        self.blue = team_blue
        self.red = team_red
        self.minute = 0
        self.baron_cooldown = 0
        self.gold_history = []

    def _calculate_win_prob(self, power_diff: float, gold_diff: float) -> float:
        total_diff = power_diff + (gold_diff / 1000.0) * 1.5
        return 1 / (1 + math.exp(-0.08 * total_diff))

    def record_gold_diff(self):
        diff = self.blue.gold - self.red.gold
        self.gold_history.append({"Minute": self.minute, f"Chênh lệch Vàng ({self.blue.name} - {self.red.name})": diff})

# ==========================================
# 3. HELPER FUNCTIONS
# ==========================================

ROLE_ALIASES = {
    "Top": ["TOP"],
    "Jungle": ["JUNGLE", "JUG", "JNG", "JG"],
    "Mid": ["MID"],
    "ADC": ["ADC", "BOT", "AD"],
    "Support": ["SUPPORT", "SUP", "SPT"]
}

def parse_excel_data(file_source):
    try:
        df = pd.read_excel(file_source)
        df.columns = df.columns.str.strip()

        # Nhận diện cột tên tuyển thủ (Player hoặc PlayerName)
        player_col = 'Player' if 'Player' in df.columns else ('PlayerName' if 'PlayerName' in df.columns else None)
        
        if not player_col or any(col not in df.columns for col in ['Team', 'Role']):
            st.error("❌ File Excel thiếu các cột cơ bản (Team, Player/PlayerName, Role).")
            return None

        if 'Year' not in df.columns:
            df['Year'] = "2024"

        stat_cols = ['MEC', 'LAN', 'MAC', 'VIS', 'TF', 'POS', 'CLU', 'SMI', 'COM', 'AGG']
        for col in stat_cols:
            if col not in df.columns:
                df[col] = 90
            else:
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(90).astype(int)

        # -----------------------------------------------------------
        # LẤY DANH SÁCH TOÀN BỘ FILE TRONG FOLDER ASSETS (LOWERCASE)
        # -----------------------------------------------------------
        assets_files = {}
        if os.path.exists("assets"):
            for f in os.listdir("assets"):
                # Lưu key là tên file viết thường (vd: "2021 faker.png") -> Value là đường dẫn thực tế ("assets/2021 faker.png")
                assets_files[f.lower()] = os.path.join("assets", f)

        all_players: List[PlayerStats] = []

        for _, row in df.iterrows():
            role_raw = str(row['Role']).strip().upper()
            player_name = str(row[player_col]).strip()
            year_str = str(row['Year']).strip().split('.')[0]
            
            # -----------------------------------------------------------
            # LOGIC GHÉP VÀ TÌM ẢNH CHÍNH XÁC (TÊN VIẾT THƯỜNG)
            # -----------------------------------------------------------
            img_path = str(row.get('Image', '')).strip()
            if not img_path or img_path == 'nan':
                # Tạo các mẫu tên file viết thường
                name_lowercase = player_name.lower()
                target_filename_year = f"{year_str} {name_lowercase}" # vd: "2021 faker"
                
                matched_path = ""
                # Duyệt qua các file có trong folder assets
                for fname_lower, real_path in assets_files.items():
                    # Bỏ đuôi file để so sánh tên
                    fname_no_ext = os.path.splitext(fname_lower)[0].strip()
                    
                    if fname_no_ext == target_filename_year:
                        matched_path = real_path
                        break
                    elif fname_no_ext == name_lowercase: # Dự phòng nếu file chỉ đặt tên là "faker.png"
                        matched_path = real_path

                img_path = matched_path

            p = PlayerStats(
                name=player_name,
                role=role_raw,
                year=year_str,
                team_origin=str(row['Team']).strip(),
                MEC=int(row['MEC']), LAN=int(row['LAN']), MAC=int(row['MAC']),
                VIS=int(row['VIS']), TF=int(row['TF']), POS=int(row['POS']),
                CLU=int(row['CLU']), SMI=int(row['SMI']), COM=int(row['COM']),
                AGG=int(row['AGG']),
                image_url=img_path
            )
            all_players.append(p)

        return all_players
    except Exception as e:
        st.error(f"Lỗi đọc dữ liệu Excel: {e}")
        return None

def generate_random_opponent_team(team_name: str, all_players: List[PlayerStats]) -> Team:
    random_players = {}
    for role_name, aliases in ROLE_ALIASES.items():
        eligible = [p for p in all_players if p.role.upper() in aliases]
        if eligible:
            random_players[role_name] = random.choice(eligible)
    return Team(name=team_name, players=random_players)

def render_player_card(player: PlayerStats, role_label: str):
    avatar_src = player.image_url if os.path.exists(player.image_url) else "https://raw.githubusercontent.com/streamlit/streamlit/main/docs/static/logo.png"
    
    st.markdown(f"""
    <div class="player-card">
        <img src="{avatar_src}" class="player-avatar" onerror="this.src='https://via.placeholder.com/150/1e293b/fbbf24?text={player.name}';">
        <div class="player-name">{player.name}</div>
        <div class="player-sub"><b>[{player.year}]</b> <b>[{role_label}]</b> {player.team_origin}</div>
        <div>
            <span class="stat-badge">⚔️ MEC:{player.MEC}</span>
            <span class="stat-badge">🧠 MAC:{player.MAC}</span>
            <span class="stat-badge">🔥 CLU:{player.CLU}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

# ==========================================
# 4. SESSION STATE & AUTO-LOAD EXCEL
# ==========================================

st.sidebar.title("📁 Quản Lý Dữ Liệu")

if "all_players" not in st.session_state:
    st.session_state.all_players = None
if "my_team_players" not in st.session_state:
    st.session_state.my_team_players = {}
if "pack_opened" not in st.session_state:
    st.session_state.pack_opened = False
if "current_options" not in st.session_state:
    st.session_state.current_options = []
if "tournament_stage" not in st.session_state:
    st.session_state.tournament_stage = 0 
if "current_opponent" not in st.session_state:
    st.session_state.current_opponent = None

# --- NẠP TỰ ĐỘNG PLAYERS_DATA.XLSX KHI KHỞI CHẠY ---
DEFAULT_EXCEL_PATH = "players_data.xlsx"
if st.session_state.all_players is None:
    if os.path.exists(DEFAULT_EXCEL_PATH):
        st.session_state.all_players = parse_excel_data(DEFAULT_EXCEL_PATH)

# --- TÙY CHỌN NẠP FILE TỪ SIDEBAR ---
uploaded_file = st.sidebar.file_uploader("Chọn file Excel khác (.xlsx)", type=["xlsx", "xls"])
if st.sidebar.button("📥 NẠP LẠI DỮ LIỆU"):
    target = uploaded_file if uploaded_file else DEFAULT_EXCEL_PATH
    players = parse_excel_data(target)
    if players:
        st.session_state.all_players = players
        st.session_state.my_team_players = {}
        st.session_state.pack_opened = False
        st.session_state.tournament_stage = 0
        st.session_state.current_opponent = None
        st.sidebar.success("✅ Nạp dữ liệu thành công!")

if not st.session_state.all_players:
    st.error("❌ Không tìm thấy tệp `players_data.xlsx` trong thư mục gốc. Vui lòng tải file Excel lên từ thanh bên trái.")
    st.stop()

# ==========================================
# 5. DRAFTING PHASE
# ==========================================

ROLES_ORDER = ["Top", "Jungle", "Mid", "ADC", "Support"]
STAGES = ["Xây Dựng Đội Hình", "Vòng Loại", "Tứ Kết", "Bán Kết", "Chung Kết"]

current_role_to_pick = None
for r in ROLES_ORDER:
    if r not in st.session_state.my_team_players:
        current_role_to_pick = r
        break

st.title("🏆 GIẢI ĐẤU WORLDS MAYHEM")

if current_role_to_pick:
    st.subheader("🎴 XÂY DỰNG ĐỘI HÌNH CỦA BẠN")
    
    cols_my_team = st.columns(5)
    for idx, r in enumerate(ROLES_ORDER):
        with cols_my_team[idx]:
            if r in st.session_state.my_team_players:
                p = st.session_state.my_team_players[r]
                render_player_card(p, r)
            else:
                st.info(f"**[{r}]**\n\n*(Đang trống)*")

    st.markdown("---")
    st.subheader(f"🎁 Mở gói tuyển thủ vị trí: **{current_role_to_pick}**")

    if not st.session_state.pack_opened:
        if st.button(f"✨ MỞ GÓI THẺ {current_role_to_pick.upper()}"):
            valid_keywords = ROLE_ALIASES.get(current_role_to_pick, [current_role_to_pick.upper()])
            eligible_players = [p for p in st.session_state.all_players if p.role.upper() in valid_keywords]
            
            if not eligible_players:
                st.error(f"❌ Không tìm thấy tuyển thủ vị trí {current_role_to_pick} trong danh sách!")
            else:
                sample_size = min(5, len(eligible_players))
                st.session_state.current_options = random.sample(eligible_players, sample_size)
                st.session_state.pack_opened = True
                st.rerun()
    else:
        num_options = len(st.session_state.current_options)
        if num_options > 0:
            st.write("👉 **Chọn 1 trong các tuyển thủ dưới đây vào đội hình:**")
            card_cols = st.columns(num_options)
            
            for idx, player in enumerate(st.session_state.current_options):
                with card_cols[idx]:
                    render_player_card(player, current_role_to_pick)
                    if st.button(f"Chọn {player.name}", key=f"pick_{idx}"):
                        st.session_state.my_team_players[current_role_to_pick] = player
                        st.session_state.pack_opened = False
                        st.session_state.current_options = []
                        st.rerun()
    st.stop()

# ==========================================
# 6. TOURNAMENT & MATCH SIMULATION
# ==========================================

if st.session_state.tournament_stage == 0:
    st.session_state.tournament_stage = 1

stage_id = st.session_state.tournament_stage
stage_name = STAGES[stage_id]

st.sidebar.markdown("---")
st.sidebar.subheader("📌 Tiến Trình Giải Đấu")
for idx in range(1, 5):
    if idx < stage_id:
        st.sidebar.success(f"✓ {STAGES[idx]}")
    elif idx == stage_id:
        st.sidebar.warning(f"▶ {STAGES[idx]}")
    else:
        st.sidebar.info(f"⚪ {STAGES[idx]}")

st.header(f"⚔️ VÒNG THI ĐẤU: {stage_name.upper()}")

OPPONENT_NAMES = {1: "Shadow Strikers", 2: "Cyber Dragons", 3: "Immortal Titans", 4: "Royal Zenith"}
opp_team_name = OPPONENT_NAMES.get(stage_id, "All-Stars Team")

if not st.session_state.current_opponent or st.session_state.current_opponent.get("stage") != stage_id:
    opp_team = generate_random_opponent_team(opp_team_name, st.session_state.all_players)
    st.session_state.current_opponent = {"stage": stage_id, "team": opp_team}

my_custom_team = Team(name="Dream Team (Player)", players=st.session_state.my_team_players)
opponent_team = st.session_state.current_opponent["team"]

# --- ĐỘI BẠN & 5 THẺ ĐỘI BẠN ---
st.subheader(f"🔵 Đội bạn: {my_custom_team.name}")
cols_blue = st.columns(5)
for idx, r in enumerate(ROLES_ORDER):
    with cols_blue[idx]:
        if r in my_custom_team.players:
            render_player_card(my_custom_team.players[r], r)

st.markdown("<br>", unsafe_allow_html=True)

# --- ĐỘI KẺ ĐỊCH & 5 THẺ ĐỘI KẺ ĐỊCH ---
st.subheader(f"🔴 Đội kẻ địch: {opponent_team.name}")
cols_red = st.columns(5)
for idx, r in enumerate(ROLES_ORDER):
    with cols_red[idx]:
        if r in opponent_team.players:
            render_player_card(opponent_team.players[r], r)

st.markdown("---")

col_b1, col_b2 = st.columns([1, 4])
with col_b1:
    if st.button("🔄 LÀM MỚI GIẢI ĐẤU"):
        st.session_state.my_team_players = {}
        st.session_state.pack_opened = False
        st.session_state.tournament_stage = 0
        st.session_state.current_opponent = None
        st.rerun()

with col_b2:
    start_btn = st.button(f"🚀 BẮT ĐẦU TRẬN ĐẤU - {stage_name.upper()}")

if start_btn:
    blue = my_custom_team
    red = opponent_team
    sim = StreamlitMatchSimulator(blue, red)

    has_first_blood = False
    has_first_tower = False
    blue_has_soul = False
    red_has_soul = False

    match_events = []

    FIRST_BLOOD_BLUE = [
        "🩸 **CHIẾN CÔNG ĐẦU!** **{killer}** đọc di chuyển cực nhạy, di chuyển ra gank và tiễn **{victim}** lên bảng đếm số!",
        "🩸 **CHIẾN CÔNG ĐẦU!** Solo kill ngoạn mục! **{killer}** outplay hoàn toàn **{victim}** bằng cú Tốc Biến né kỹ năng!"
    ]
    FIRST_BLOOD_RED = [
        "🩸 **CHIẾN CÔNG ĐẦU BỊ MẤT!** **{killer}** phối hợp di chuyển gọi người, Băng Trụ tàn nhẫn kết liễu **{victim}**!",
        "🩸 **CHIẾN CÔNG ĐẦU BỊ MẤT!** **{victim}** dâng cao mất tầm nhìn, lập tức bị **{killer}** bắt bài dồn sát thương nằm xuống!"
    ]
    FIRST_TOWER_BLUE = ["🏛️ **TRỤ ĐẦU!** **{mvp}** điều nhịp lính cực chuẩn, đẩy thẳng đội hình dứt điểm công trình đầu tiên!"]
    FIRST_TOWER_RED = ["🏛️ **MẤT TRỤ ĐẦU!** **{mvp}** bên đối phương di chuyển tạo sức ép, ép hạ thành công dàn trụ đầu tiên!"]

    KILL_TEXTS_BLUE = ["**{killer}** giữ vị trí cực đẹp trong combat, xả sát thương hạ gục **{victim}**.", "Pha phản gank sắc bén! **{killer}** đọc bản đồ xuất thần tiễn **{victim}** lên bảng đếm số."]
    KILL_TEXTS_RED = ["**{killer}** phục kích trong góc tối, dồn sát thương bất ngờ hạ gục **{victim}**.", "Sơ hở vị trí! **{victim}** bị **{killer}** quấy rối và bắt bớ thành công."]

    DRAGON_STEAL_BLUE = ["🔥 **CƯỚP RỒNG NGOẠN MỤC!** **{jungle}** căn thời điểm máu chuẩn từng milisec, Trừng Phạt cướp trắng Rồng trước mặt đối phương!"]
    DRAGON_STEAL_RED = ["🔥 **MẤT RỒNG CỰC ĐẮNG!** **{jungle}** bên đối phương căn sát thương tốt hơn, cướp Rồng thành công ngay trước tay phe ta!"]

    SOUL_TEXTS_BLUE = ["🐉 **LINH HỒN RỒNG THUỘC VỀ PHE TA!** **{jungle}** đè góc nhìn xuất sắc, dứt điểm Rồng thứ 4 mang về Bùa Lợi Linh Hồn Rồng!"]
    SOUL_TEXTS_RED = ["🐉 **ĐỐI PHƯƠNG LẤY ĐƯỢC LINH HỒN RỒNG!** **{jungle}** đối thủ trừng phạt chuẩn xác, chính thức ăn thành công Linh Hồn Rồng!"]

    ELDER_STEAL_BLUE = ["💥🚨 **CƯỚP RỒNG NGÀN TUỔI THẦN THÁNH!** **{jungle}** hóa thần, dùng chiêu thức lướt vào cướp thành công RỒNG NGÀN TUỔI trên chấm máu tử!"]
    ELDER_STEAL_RED = ["💥🚨 **BỊ CƯỚP RỒNG NGÀN TUỔI!** Thảm họa! **{jungle}** đối phương rình rập và cướp mất Rồng Ngàn Tuổi ngay trên tay phe ta!"]
    ELDER_NORMAL_BLUE = ["🐉⚡ **GIÀNH ĐƯỢC RỒNG NGÀN TUỔI!** **{mvp}** mở combat mãn nhãn, **{jungle}** Trừng Phạt gọn gàng sở hữu bùa kết liễu!"]
    ELDER_NORMAL_RED = ["🐉⚡ **ĐỐI THỦ ĂN ĐƯỢC RỒNG NGÀN TUỔI!** **{mvp}** bên đối phương càn quét giao tranh, giúp đối thủ lấy được Bùa Rồng!"]

    for m in range(3, 16, 3):
        sim.minute = m
        prob_blue = sim._calculate_win_prob(blue.get_phase_power("EARLY") - red.get_phase_power("EARLY"), blue.gold - red.gold)
        blue_roles = list(blue.players.keys()); red_roles = list(red.players.keys())

        if random.random() < prob_blue:
            killer = blue.players[random.choice(blue_roles)].name
            victim = red.players[random.choice(red_roles)].name
            blue.kills += 1; blue.gold += 300; red.gold += 100
            tmpl = random.choice(FIRST_BLOOD_BLUE) if not has_first_blood else random.choice(KILL_TEXTS_BLUE)
            has_first_blood = True
            match_events.append({"text": tmpl.format(killer=killer, victim=victim), "is_good": True})
        else:
            killer = red.players[random.choice(red_roles)].name
            victim = blue.players[random.choice(blue_roles)].name
            red.kills += 1; red.gold += 300; blue.gold += 100
            tmpl = random.choice(FIRST_BLOOD_RED) if not has_first_blood else random.choice(KILL_TEXTS_RED)
            has_first_blood = True
            match_events.append({"text": tmpl.format(killer=killer, victim=victim), "is_good": False})

        blue.gold += 1800; red.gold += 1800
        sim.record_gold_diff()

    for m in range(18, 26, 3):
        sim.minute = m
        macro_diff = (blue.get_stat_avg("MAC") + blue.get_stat_avg("VIS")) - (red.get_stat_avg("MAC") + red.get_stat_avg("VIS"))
        prob_blue = sim._calculate_win_prob(blue.get_phase_power("MID") - red.get_phase_power("MID") + macro_diff, blue.gold - red.gold)
        p_blue_jungle = blue.players.get("Jungle", random.choice(list(blue.players.values()))).name
        p_red_jungle = red.players.get("Jungle", random.choice(list(red.players.values()))).name

        if random.random() < prob_blue:
            blue.kills += 2; red.kills += 1; blue.dragons += 1; blue.gold += 3200; red.gold += 2200
            mvp_p = random.choice(list(blue.players.values())).name
            if not has_first_tower:
                has_first_tower = True; blue.towers += 1; blue.gold += 500
                match_events.append({"text": random.choice(FIRST_TOWER_BLUE).format(mvp=mvp_p), "is_good": True})

            if blue.dragons == 4 and not blue_has_soul:
                blue_has_soul = True
                match_events.append({"text": random.choice(SOUL_TEXTS_BLUE).format(jungle=p_blue_jungle, mvp=mvp_p), "is_good": True})
            elif random.random() < 0.25:
                match_events.append({"text": random.choice(DRAGON_STEAL_BLUE).format(jungle=p_blue_jungle), "is_good": True})
            else:
                match_events.append({"text": f"**{mvp_p}** tỏa sáng rực rỡ! Tung kỹ năng khống chế diện rộng, làm chủ hang Rồng (+2 Kills, +1 Rồng).", "is_good": True})
        else:
            red.kills += 2; blue.kills += 1; red.dragons += 1; red.gold += 3200; blue.gold += 2200
            mvp_p = random.choice(list(red.players.values())).name
            if not has_first_tower:
                has_first_tower = True; red.towers += 1; red.gold += 500
                match_events.append({"text": random.choice(FIRST_TOWER_RED).format(mvp=mvp_p), "is_good": False})

            if red.dragons == 4 and not red_has_soul:
                red_has_soul = True
                match_events.append({"text": random.choice(SOUL_TEXTS_RED).format(jungle=p_red_jungle, mvp=mvp_p), "is_good": False})
            elif random.random() < 0.25:
                match_events.append({"text": random.choice(DRAGON_STEAL_RED).format(jungle=p_red_jungle), "is_good": False})
            else:
                match_events.append({"text": f"**{mvp_p}** lên tiếng! Bắt bài góc di chuyển đối phương, thắng giao tranh Rồng (+2 Kills, +1 Rồng).", "is_good": False})
        sim.record_gold_diff()

    sim.minute = 24
    winner_team = None

    while sim.minute < 50:
        sim.minute += 4
        if sim.baron_cooldown > 0: sim.baron_cooldown -= 4
        blue_p = blue.get_phase_power("LATE") * (1 + (blue.get_stat_avg("CLU") - 90)/100)
        red_p = red.get_phase_power("LATE") * (1 + (red.get_stat_avg("CLU") - 90)/100)
        prob_blue = sim._calculate_win_prob(blue_p - red_p, blue.gold - red.gold)

        is_blue_win = random.random() < prob_blue
        winner = blue if is_blue_win else red
        loser = red if is_blue_win else blue
        p_blue_jungle = blue.players.get("Jungle", random.choice(list(blue.players.values()))).name
        p_red_jungle = red.players.get("Jungle", random.choice(list(red.players.values()))).name
        clutch_player = max(winner.players.values(), key=lambda p: p.CLU).name
        kills_gained = random.randint(3, 4)
        winner.kills += kills_gained; winner.gold += kills_gained * 300

        if sim.minute >= 32 and random.random() < 0.40:
            is_steal = random.random() < 0.30
            winner.gold += 3000; winner.towers += 2
            if is_blue_win:
                match_events.append({"text": random.choice(ELDER_STEAL_BLUE if is_steal else ELDER_NORMAL_BLUE).format(jungle=p_blue_jungle, mvp=clutch_player), "is_good": True})
            else:
                match_events.append({"text": random.choice(ELDER_STEAL_RED if is_steal else ELDER_NORMAL_RED).format(jungle=p_red_jungle, mvp=clutch_player), "is_good": False})
        elif sim.baron_cooldown <= 0:
            winner.barons += 1; winner.towers += 2; winner.gold += 2500; sim.baron_cooldown = 7
            match_events.append({"text": f"**GIAO TRANH BARON!** **{clutch_player}** thi đấu xuất thần, giúp đội nhà hạ {kills_gained} người và ăn **BARON**!", "is_good": is_blue_win})
        else:
            winner.towers += 2; winner.gold += 1500
            match_events.append({"text": f"**SỨC ẾP CỰC ĐẠI!** **{clutch_player}** càn quét hàng tiên phong đối phương, hạ {kills_gained} người và bẻ gãy 2 Trụ!", "is_good": is_blue_win})

        sim.record_gold_diff()

        if winner.towers >= 8 or (winner.gold - loser.gold) > 11000:
            match_events.append({"text": f"💥 **{clutch_player} TỎA SÁNG RỰC RỠ, HỦY DIỆN NHÀ CHÍNH MANG VỀ CHIẾN THẮNG CHUNG CUỘC!**", "is_good": is_blue_win})
            winner_team = winner
            break

    if not winner_team:
        winner_team = blue if blue.gold > red.gold else red
        is_blue_win = (winner_team == blue)
        match_events.append({"text": f"Trận đấu kết thúc. Đội của bạn {'giành chiến thắng' if is_blue_win else 'bị đánh bại'} nhờ chênh lệch tài nguyên!", "is_good": is_blue_win})

    # --- LIVE MATCH FEED DÒNG NGANG ---
    st.subheader("📡 Live Match Feed")
    feed_container = st.container()

    for event in match_events:
        with feed_container:
            if event["is_good"]:
                st.success(event["text"])
            else:
                st.error(event["text"])
                
        time.sleep(1.5)

    # --- SUMMARY & TOURNAMENT PROGRESSION ---
    st.markdown("---")
    
    if winner_team == blue:
        st.balloons()
        st.success(f"🎉 **CHÚC MỪNG! BẠN ĐÃ THẮNG {stage_name.upper()}!**")
        if stage_id < 4:
            if st.button(f"➡️ TIẾN VÀO {STAGES[stage_id + 1].upper()}"):
                st.session_state.tournament_stage += 1
                st.session_state.current_opponent = None
                st.rerun()
        else:
            st.title("🏆 CHÚC MỪNG BẠN ĐÃ TRỞ THÀNH NHÀ VÔ ĐỊCH THẾ GIỚI! 🏆")
    else:
        st.error(f"❌ **BẠN ĐÃ THẤT BẠI TẠI {stage_name.upper()}!** Hành trình giải đấu dừng lại tại đây.")
        if st.button("🔄 THỬ LẠI TỪ VÒNG LOẠI"):
            st.session_state.tournament_stage = 1
            st.session_state.current_opponent = None
            st.rerun()