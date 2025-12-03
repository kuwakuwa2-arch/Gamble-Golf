import streamlit as st
import pandas as pd
from datetime import date

st.set_page_config(page_title="Gambling Golf", page_icon="⛳", layout="centered")

# ==========================
# ヘッダー（タイトル＋「枋」捺印）
# ==========================
def render_app_title():
    title_html = """
    <div style="display:flex; align-items:flex-end; gap:8px; margin-bottom:0.5rem;">
      <div style="font-size:32px; font-weight:700;">⛳ Gambling Golf</div>
      <div style="
        border:2px solid #c0392b;
        color:#c0392b;
        font-weight:bold;
        font-size:14px;
        padding:2px 6px;
        line-height:1;
        transform:translateY(-2px);
        ">
        枋
      </div>
    </div>
    """
    st.markdown(title_html, unsafe_allow_html=True)


# ==========================
# セッション初期化
# ==========================
def init_state():
    ss = st.session_state
    ss.setdefault("stage", "CONFIG")  # CONFIG -> MEMBERS -> HANDICAP -> SCORES -> RESULT
    # モード:
    #   - 通常モード
    #   - 勝敗ポイント（ハンデなし）
    #   - 勝敗ポイント（ハンデあり）
    ss.setdefault("mode", "通常モード")
    ss.setdefault("n_players", 8)
    ss.setdefault("tournament_name", "")
    ss.setdefault("memo", "")
    ss.setdefault("play_date", date.today())
    ss.setdefault("players_df", None)    # 名前・チーム
    ss.setdefault("handicap_df", None)   # 個人ハンデ
    ss.setdefault("score_df", None)      # スコア
    ss.setdefault("history", [])         # 起動中だけの履歴

init_state()


def mode_use_handicap() -> bool:
    return "ハンデあり" in st.session_state.mode


def mode_use_shohai() -> bool:
    return "勝敗ポイント" in st.session_state.mode


# ==========================
# 勝敗ポイント計算（NETベース）
# ==========================
def calc_shohai_points(net_df: pd.DataFrame) -> pd.DataFrame:
    """
    NET を使って総当たりで +1 / -1 / 0 を付与
    """
    df = net_df[["名前", "チーム", "NET"]].copy()
    df = df.dropna(subset=["NET"]).reset_index(drop=True)
    n = len(df)
    if n == 0:
        return pd.DataFrame()

    df["勝敗Pt"] = 0

    for i in range(n):
        for j in range(i + 1, n):
            ni = df.at[i, "NET"]
            nj = df.at[j, "NET"]
            if ni < nj:           # i の勝ち
                df.at[i, "勝敗Pt"] += 1
                df.at[j, "勝敗Pt"] -= 1
            elif ni > nj:         # j の勝ち
                df.at[i, "勝敗Pt"] -= 1
                df.at[j, "勝敗Pt"] += 1
            # 同点は両者 0

    # 点数が多い順に順位
    df["勝敗順位"] = df["勝敗Pt"].rank(method="min", ascending=False)
    return df


# ==========================
# 共通：個人＋チーム集計
# ==========================
def calc_results(players_df, handicap_df, score_df, use_handicap: bool):
    if players_df is None or handicap_df is None or score_df is None:
        return pd.DataFrame(), None

    df = players_df.merge(handicap_df, on="名前", how="left").merge(score_df, on="名前", how="left")

    # 数値に変換
    for col in ["INスコア", "OUTスコア", "INハンデ", "OUTハンデ"]:
        if col not in df.columns:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    df["TOTAL"] = df["INスコア"] + df["OUTスコア"]

    if use_handicap:
        df["ハンデ計"] = df["INハンデ"] + df["OUTハンデ"]
        df["NET"] = df["TOTAL"] - df["ハンデ計"]
    else:
        df["ハンデ計"] = 0
        df["NET"] = df["TOTAL"]  # ハンデなしの場合は TOTAL=NET

    # 個人順位
    valid_total = df[df["TOTAL"] > 0].copy()
    if not valid_total.empty:
        valid_total["グロス順位"] = valid_total["TOTAL"].rank(method="min", ascending=True)
    else:
        valid_total["グロス順位"] = pd.NA

    valid_net = df[df["TOTAL"] > 0].copy()
    if not valid_net.empty:
        valid_net["NET順位"] = valid_net["NET"].rank(method="min", ascending=True)
    else:
        valid_net["NET順位"] = pd.NA

    df = df.merge(valid_total[["名前", "グロス順位"]], on="名前", how="left") \
           .merge(valid_net[["名前", "NET順位"]], on="名前", how="left")

    # チームNET合計
    team_df = None
    if "チーム" in df.columns:
        tmp = df.groupby("チーム", dropna=True).agg(
            NET合計=("NET", "sum"),
            メンバー数=("名前", "count"),
        ).reset_index()
        if not tmp.empty:
            tmp["チーム順位"] = tmp["NET合計"].rank(method="min", ascending=True)
            team_df = tmp

    return df, team_df


# ==========================
# CONFIG 画面
# ==========================
def screen_config():
    render_app_title()
    st.subheader("大会設定")

    col1, col2 = st.columns(2)
    with col1:
        st.session_state.tournament_name = st.text_input("大会名（任意）", st.session_state.tournament_name)
        st.session_state.memo = st.text_area("メモ（ゴルフ場名・天気・一言など）", st.session_state.memo, height=80)
    with col2:
        st.session_state.play_date = st.date_input("日付", st.session_state.play_date)

        # 人数：スライダー＋数値入力
        st.write("参加人数")
        col_n1, col_n2 = st.columns([3, 2])
        with col_n1:
            n_slider = st.slider(
                "人数（スライダー）",
                1, 100,
                st.session_state.n_players,
                label_visibility="collapsed",
            )
        with col_n2:
            n_input = st.number_input(
                "",
                min_value=1, max_value=100,
                value=st.session_state.n_players,
                step=1,
                label_visibility="collapsed",
            )

        # どちらか動いた方を優先
        if n_slider != st.session_state.n_players:
            st.session_state.n_players = int(n_slider)
        elif n_input != st.session_state.n_players:
            st.session_state.n_players = int(n_input)

        st.session_state.mode = st.radio(
            "モード",
            ["通常モード", "勝敗ポイント（ハンデなし）", "勝敗ポイント（ハンデあり）"],
            index=["通常モード", "勝敗ポイント（ハンデなし）", "勝敗ポイント（ハンデあり）"].index(
                st.session_state.mode
            ) if st.session_state.mode in ["通常モード", "勝敗ポイント（ハンデなし）", "勝敗ポイント（ハンデあり）」] else 0,
        )

    st.markdown("---")

    # 起動中だけの履歴読み込み（オプション）
    if st.session_state.history:
        st.markdown("#### 過去大会（この起動中だけの履歴）から読み込み")
        options = [f"{i+1}. {h['tournament_name']} ({h['play_date']})" for i, h in enumerate(st.session_state.history)]
        idx = st.selectbox("履歴を選択（任意）", ["選択しない"] + options)
        if idx != "選択しない":
            i = int(idx.split(".")[0]) - 1
            h = st.session_state.history[i]
            st.session_state.tournament_name = h["tournament_name"]
            st.session_state.memo = h["memo"]
            st.session_state.play_date = date.fromisoformat(h["play_date"])
            st.session_state.players_df = pd.DataFrame(h["players_df"])
            st.session_state.handicap_df = pd.DataFrame(h["handicap_df"])
            st.session_state.score_df = pd.DataFrame(h["score_df"])
            st.session_state.n_players = len(st.session_state.players_df)
            st.info("履歴を読み込みました。メンバー画面から編集できます。")

    if st.button("メンバー入力へ ▶"):
        n = st.session_state.n_players
        # 履歴から読んでいない場合のみ初期化
        if st.session_state.players_df is None or len(st.session_state.players_df) != n:
            st.session_state.players_df = pd.DataFrame({
                "名前": [f"Player{i+1}" for i in range(n)],
                "チーム": ["" for _ in range(n)],
            })
            st.session_state.handicap_df = pd.DataFrame({
                "名前": st.session_state.players_df["名前"],
                "INハンデ": [0] * n,
                "OUTハンデ": [0] * n,
            })
            st.session_state.score_df = pd.DataFrame({
                "名前": st.session_state.players_df["名前"],
                "INスコア": [0] * n,
                "OUTスコア": [0] * n,
            })
        st.session_state.stage = "MEMBERS"
        st.experimental_rerun()


# ==========================
# MEMBERS 画面
# ==========================
def screen_members():
    render_app_title()
    st.header("メンバー・チーム入力")
    st.caption("※ 名前とチーム名を入力（チーム戦不要ならチーム列は空白でOK）")

    df = st.session_state.players_df.copy()
    df_display = df.copy()
    df_display.insert(0, "No", range(1, len(df_display) + 1))

    edited = st.data_editor(
        df_display,
        num_rows="fixed",
        use_container_width=True,
        hide_index=True,
        disabled=["No"],
        key="members_editor",
    )

    edited = edited.drop(columns=["No"])
    st.session_state.players_df = edited

    # 名前変更をハンデ・スコア側にも反映
    names = edited["名前"].tolist()
    st.session_state.handicap_df["名前"] = names
    st.session_state.score_df["名前"] = names

    col_back, col_next = st.columns(2)
    if col_back.button("◀ 設定に戻る"):
        st.session_state.stage = "CONFIG"
        st.experimental_rerun()

    if mode_use_handicap():
        next_label = "ハンデ入力へ ▶"
    else:
        next_label = "スコア入力へ ▶"

    if col_next.button(next_label):
        st.session_state.stage = "HANDICAP" if mode_use_handicap() else "SCORES"
        st.experimental_rerun()


# ==========================
# HANDICAP 画面
# ==========================
def screen_handicap():
    render_app_title()
    st.header("ハンデ入力（縦方向）")

    st.caption("※ 各プレイヤーの IN / OUT ハンデを入力（不要なら 0 のままでOK）")

    df = st.session_state.handicap_df.copy()
    df_disp = df.copy()
    df_disp.insert(0, "No", range(1, len(df_disp) + 1))

    edited = st.data_editor(
        df_disp,
        num_rows="fixed",
        use_container_width=True,
        hide_index=True,
        disabled=["No"],
        key="handicap_editor",
    )
    edited = edited.drop(columns=["No"])
    st.session_state.handicap_df = edited

    col_back, col_next = st.columns(2)
    if col_back.button("◀ メンバーに戻る"):
        st.session_state.stage = "MEMBERS"
        st.experimental_rerun()

    if col_next.button("スコア入力へ ▶"):
        st.session_state.stage = "SCORES"
        st.experimental_rerun()


# ==========================
# SCORES 画面
# ==========================
def screen_scores():
    render_app_title()
    st.header("スコア入力")

    st.caption("※ 各プレイヤーの IN / OUT スコアを入力して、下のボタンから結果発表へ進みます。")

    df = st.session_state.score_df.copy()
    df_disp = df.copy()
    df_disp.insert(0, "No", range(1, len(df_disp) + 1))

    edited = st.data_editor(
        df_disp,
        num_rows="fixed",
        use_container_width=True,
        hide_index=True,
        disabled=["No"],
        key="score_editor",
    )
    edited = edited.drop(columns=["No"])
    st.session_state.score_df = edited

    col_back, col_next = st.columns(2)
    back_label = "◀ ハンデ入力に戻る" if mode_use_handicap() else "◀ メンバーに戻る"
    if col_back.button(back_label):
        st.session_state.stage = "HANDICAP" if mode_use_handicap() else "MEMBERS"
        st.experimental_rerun()

    if col_next.button("結果発表 ▶"):
        st.session_state.stage = "RESULT"
        st.experimental_rerun()


# ==========================
# RESULT 画面
# ==========================
def screen_result():
    render_app_title()
    st.header("結果発表")

    players_df = st.session_state.players_df
    handicap_df = st.session_state.handicap_df
    score_df = st.session_state.score_df

    full_df, team_df = calc_results(players_df, handicap_df, score_df, use_handicap=mode_use_handicap())

    # ---- 勝敗ポイント ----
    shohai_show = pd.DataFrame()
    if mode_use_shohai():
        st.subheader("個人戦（勝敗ポイント順位）")
        shohai_df = calc_shohai_points(full_df)
        if shohai_df.empty:
            st.info("勝敗ポイントを出すには NET が必要です。（スコアとハンデを確認してください）")
        else:
            shohai_show = shohai_df.sort_values(
                ["勝敗順位", "勝敗Pt", "NET"], ascending=[True, False, True]
            ).reset_index(drop=True)
            shohai_show.insert(0, "順位", shohai_show["勝敗順位"].astype(int))
            st.dataframe(
                shohai_show[["順位", "名前", "チーム", "NET", "勝敗Pt"]],
                use_container_width=True,
                hide_index=True,
            )

    # ---- NET 順位 ----
    st.subheader("個人戦（NET 順位）")
    net_valid = full_df[full_df["TOTAL"] > 0].dropna(subset=["NET順位"])
    net_show = pd.DataFrame()
    if net_valid.empty:
        st.info("スコアが未入力のため、まだ NET 順位を出せません。")
    else:
        net_show = net_valid.sort_values(["NET順位", "NET", "TOTAL"]).reset_index(drop=True)
        net_show.insert(0, "順位", net_show["NET順位"].astype(int))
        st.dataframe(
            net_show[["順位", "名前", "チーム",
                      "INスコア", "OUTスコア", "INハンデ", "OUTハンデ",
                      "TOTAL", "NET"]],
            use_container_width=True,
            hide_index=True,
        )

    # ---- グロス順位 ----
    st.subheader("個人戦（グロス TOTAL 順位）")
    gross_valid = full_df[full_df["TOTAL"] > 0].dropna(subset=["グロス順位"])
    gross_show = pd.DataFrame()
    if gross_valid.empty:
        st.info("グロス順位を出すにはスコア入力が必要です。")
    else:
        gross_show = gross_valid.sort_values(["グロス順位", "TOTAL"]).reset_index(drop=True)
        gross_show.insert(0, "順位", gross_show["グロス順位"].astype(int))
        st.dataframe(
            gross_show[["順位", "名前", "チーム",
                        "INスコア", "OUTスコア", "TOTAL"]],
            use_container_width=True,
            hide_index=True,
        )

    # ---- チーム戦 ----
    st.subheader("チーム戦（NET 合計 順）")
    team_show = pd.DataFrame()
    if team_df is None or team_df.empty:
        st.caption("※ チーム名が入力されていないか、NETが未計算です。")
    else:
        team_show = team_df.sort_values(["チーム順位", "NET合計"]).reset_index(drop=True)
        team_show.insert(0, "順位", team_show["チーム順位"].astype(int))
        st.dataframe(
            team_show[["順位", "チーム", "NET合計", "メンバー数"]],
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("---")

    # 履歴に保存（起動中のみ）
    if st.button("この大会を履歴に追加（起動中のみ有効）"):
        try:
            st.session_state.history.append({
                "tournament_name": st.session_state.tournament_name,
                "memo": st.session_state.memo,
                "play_date": str(st.session_state.play_date),
                "players_df": players_df.to_dict(orient="list"),
                "handicap_df": handicap_df.to_dict(orient="list"),
                "score_df": score_df.to_dict(orient="list"),
            })
            st.success("履歴に追加しました。設定画面から再利用できます。")
        except Exception as e:
            st.error(f"履歴保存でエラーが発生しました: {e}")

    # ---- テキスト共有 ----
    st.subheader("テキスト共有用（コピーしてLINE・メモへ）")

    lines = []
    if st.session_state.tournament_name:
        lines.append(f"🏆 {st.session_state.tournament_name}")
    lines.append(f"📅 {st.session_state.play_date.strftime('%Y/%m/%d')}")
    if st.session_state.memo:
        lines.append(f"📝 {st.session_state.memo}")
    lines.append("")

    if mode_use_shohai() and not shohai_show.empty:
        lines.append("【個人戦（勝敗ポイント）】")
        for _, row in shohai_show.iterrows():
            lines.append(
                f"{int(row['順位'])}位 {row['名前']}  Pt: {int(row['勝敗Pt'])}  NET: {int(row['NET'])}"
            )
        lines.append("")

    if not net_show.empty:
        lines.append("【個人戦（NET）】")
        for _, row in net_show.iterrows():
            lines.append(
                f"{int(row['順位'])}位 {row['名前']}  NET: {int(row['NET'])}  TOTAL: {int(row['TOTAL'])}"
            )
        lines.append("")

    if not team_show.empty:
        lines.append("【チーム戦（NET合計）】")
        for _, row in team_show.iterrows():
            lines.append(
                f"{int(row['順位'])}位 {row['チーム']}  NET合計: {int(row['NET合計'])}（{int(row['メンバー数'])}人）"
            )
        lines.append("")

    share_text = "\n".join(lines) if lines else "まだ集計できるデータがありません。"
    st.text_area("この内容をコピーして共有してください。", value=share_text, height=220)

    st.markdown("---")
    col_back, col_reset = st.columns(2)
    if col_back.button("◀ スコア入力に戻る"):
        st.session_state.stage = "SCORES"
        st.experimental_rerun()
    if col_reset.button("新しい大会を始める 🔁"):
        keep_history = st.session_state.history  # 履歴だけ残す
        st.session_state.clear()
        st.session_state.history = keep_history
        init_state()
        st.experimental_rerun()


# ==========================
# 画面遷移
# ==========================
stage = st.session_state.stage

if stage == "CONFIG":
    screen_config()
elif stage == "MEMBERS":
    screen_members()
elif stage == "HANDICAP":
    if mode_use_handicap():
        screen_handicap()
    else:
        st.session_state.stage = "SCORES"
        screen_scores()
elif stage == "SCORES":
    screen_scores()
elif stage == "RESULT":
    screen_result()
else:
    st.session_state.stage = "CONFIG"
    screen_config()
