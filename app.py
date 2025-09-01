# app.py — ESP32-S3 Remote + Menu Icons (highlight) + Detail Views (DHT Gauges, Ultrasonic Radar, LDR Brightness)
import time
import requests
import streamlit as st
import plotly.graph_objects as go
import matplotlib.pyplot as plt

st.set_page_config(page_title="ESP32-S3 Remote", page_icon="🛰️", layout="centered")

# ---------- Sidebar: Connection ----------
if "base" not in st.session_state:
    st.session_state.base = "http://10.134.96.85"  # ganti sesuai IP ESP32

with st.sidebar:
    st.header("Connection")
    base = st.text_input("ESP32 URL", st.session_state.base,
                         help="Contoh: http://192.168.18.162 (HTTP saja)")
    if not base.startswith(("http://", "https://")):
        base = "http://" + base
    base = "http://" + base.split("://", 1)[1]
    st.session_state.base = base.rstrip("/")

    c = st.columns(2)
    with c[0]:
        timeout = st.number_input("Timeout (s)", 0.5, 10.0, 2.0, 0.5)
    with c[1]:
        interval = st.number_input("Refresh (s)", 0.2, 10.0, 2.0, 0.1)

    if st.button("Reset Log"):
        for k in ("log_temp", "log_hum", "log_time"):
            st.session_state[k] = []

    if st.button("Test"):
        try:
            _ = requests.get(st.session_state.base + "/", timeout=timeout)
        except Exception:
            pass  # tidak menampilkan notifikasi apa pun

# ---------- Session-state logging ----------
for k, v in (("log_temp", []), ("log_hum", []), ("log_time", [])):
    if k not in st.session_state:
        st.session_state[k] = v

# ---------- Helpers ----------
def send_cmd(key: str):
    try:
        r = requests.get(st.session_state.base + "/cmd",
                         params={"key": key}, timeout=timeout)
        r.raise_for_status()
        # tidak ada toast/notifikasi
    except Exception:
        pass  # tidak ada notifikasi

def get_status():
    try:
        r = requests.get(st.session_state.base + "/status", timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None  # tidak ada notifikasi

# urutan slide harus sama dengan firmware
SLIDES = [
    "DHT22",
    "Ultrasonic",
    "LDR + Relay",
    "Water Alert",
    "Sensor Warna",
    "Tangki Kilang",
    "LDR + US + Water",
]

def goto_slide(target_title: str, current_index: int):
    """Navigasi ke slide target dengan LEFT/RIGHT (tanpa SELECT)."""
    if target_title not in SLIDES or current_index is None:
        return
    target_idx = SLIDES.index(target_title)
    n = len(SLIDES)
    right_steps = (target_idx - current_index) % n
    left_steps  = (current_index - target_idx) % n
    if right_steps <= left_steps:
        for _ in range(right_steps):
            send_cmd("RIGHT")
            time.sleep(0.08)
    else:
        for _ in range(left_steps):
            send_cmd("LEFT")
            time.sleep(0.08)

def gauge(value, title, vmin, vmax, unit, bar_color, steps=None):
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number={'suffix': unit},
        title={'text': title},
        gauge={
            'axis': {'range': [vmin, vmax]},
            'bar': {'color': bar_color},
            'steps': steps or []
        }
    ))
    fig.update_layout(margin=dict(l=10, r=10, t=30, b=10), height=240)
    return fig

def line_chart(xs, ys, name, color, ytitle, height=220):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines+markers",
                             name=name, line=dict(color=color)))
    fig.update_layout(margin=dict(l=15, r=15, t=25, b=25),
                      height=height, yaxis_title=ytitle, xaxis_title="Time")
    return fig

def clamp01(x):
    try:
        return max(0.0, min(1.0, float(x)))
    except:
        return 0.0

# ---------- Konstanta sinkron dgn firmware (mapping & logic) ----------
# Mapping Ultrasonic → % level Tangki (default firmware)
TANK_D_FULL_CM  = 5.0    # jarak saat FULL
TANK_D_EMPTY_CM = 20.0   # jarak saat EMPTY

# Ambang logic Combo (US aktif jika jarak <= 30 cm)
COMBO_US_THRESH_CM = 30.0

# ---------- Header ----------
st.title("ESP32-S3 • Remote & Realtime")

# ---------- Controls (navigasi fisik)
c1, c2, c3, c4 = st.columns(4)
with c1: st.button("⬅️ LEFT",  use_container_width=True, on_click=lambda: send_cmd("LEFT"))
with c2: st.button("✅ SELECT", use_container_width=True, type="primary",
                   on_click=lambda: send_cmd("SELECT"))
with c3: st.button("➡️ RIGHT", use_container_width=True, on_click=lambda: send_cmd("RIGHT"))
with c4: st.button("↩️ BACK",  use_container_width=True, on_click=lambda: send_cmd("BACK"))

st.divider()

# ---------- Live Status ----------
status = get_status()
if status:
    mode  = status.get("mode", "menu")
    slide = status.get("slide", 0)
    title = status.get("title", "-")
    temp  = status.get("temp", None)
    hum   = status.get("hum", None)
    dist  = status.get("dist", None)

    # opsional (bisa None bila firmware tidak kirim)
    ldr_pct = status.get("ldr_pct", None)   # 0..100 ambient brightness
    lamp_on = status.get("lamp_on", None)   # bool (relay ON?)

    # ---- TAMBAHAN: field Sensor Warna dari firmware (/status)
    color_r   = status.get("color_r", None)
    color_g   = status.get("color_g", None)
    color_b   = status.get("color_b", None)
    color_hex = status.get("color_hex", "")

    # ---- TAMBAHAN: Water state dari firmware (/status)
    water     = status.get("water", None)   # True/False atau None

    iptxt = status.get("ip", "")
    st.caption(f"Mode: **{mode}** • Slide: **{slide} · {title}** • IP: `{iptxt}`")

    # ====== MENU: grid icon + highlight sinkron dengan TFT ======
    if mode == "menu":
        st.subheader("Pilih Sensor")
        ICONS = {
            "DHT22": "🌡️💧",
            "Ultrasonic": "📡",
            "LDR + Relay": "💡🔌",
            "Water Alert": "🚨💧",
            "Sensor Warna": "🎨",
            "Tangki Kilang": "🛢️",
            "LDR + US + Water": "🧠🔀",
        }
        rows = [
            ["DHT22", "Ultrasonic", "LDR + Relay"],
            ["Water Alert", "Sensor Warna", "Tangki Kilang"],
            ["LDR + US + Water", None, None],
        ]
        for row in rows:
            cols = st.columns(3)
            for i, name in enumerate(row):
                with cols[i]:
                    if name is None:
                        st.empty()
                        continue
                    is_active = (name == title)
                    bg     = "#1e293b" if not is_active else "#2563eb"
                    fg     = "#eaeef6" if not is_active else "#ffffff"
                    border = "1px solid #233" if not is_active else "2px solid #93c5fd"
                    shadow = "none" if not is_active else "0 0 0 3px rgba(147,197,253,0.25)"

                    st.markdown(
                        f"""
                        <div style="padding:12px;border-radius:14px;background:{bg};
                                    border:{border};color:{fg};text-align:center;
                                    box-shadow:{shadow}">
                          <div style="font-size:32px;line-height:1.1">{ICONS.get(name,'🔧')}</div>
                          <div style="margin-top:6px;font-weight:600">{name}</div>
                          <div style="font-size:12px;opacity:.8;margin-top:4px">
                            {'(aktif)' if is_active else '&nbsp;'}
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                    st.button("Arahkan", key=f"go_{name}", use_container_width=True,
                              on_click=lambda n=name, idx=slide: goto_slide(n, idx))

    # ====== DETAIL DHT22 ======
    elif mode == "detail" and title == "DHT22":
        tval = 30.5 if temp is None else float(temp)
        hval = None if hum is None else float(hum)

        st.session_state.log_time.append(time.strftime("%H:%M:%S"))
        st.session_state.log_temp.append(tval)
        st.session_state.log_hum.append(hval if hval is not None else None)

        col1, col2 = st.columns(2)
        with col1:
            fig_t = gauge(
                value=tval, title="Temperature", vmin=0, vmax=50, unit=" C",
                bar_color="red",
                steps=[{'range':[0,25],'color':'#DCEBFF'}, {'range':[25,50],'color':'#FFD9A8'}]
            )
            st.plotly_chart(fig_t, use_container_width=True)

            if len(st.session_state.log_time) > 1:
                fig_t_line = line_chart(
                    xs=st.session_state.log_time,
                    ys=st.session_state.log_temp,
                    name="Temp (C)",
                    color="red",
                    ytitle="C"
                )
                st.plotly_chart(fig_t_line, use_container_width=True)

        with col2:
            if hval is not None:
                fig_h = gauge(
                    value=hval, title="Humidity", vmin=0, vmax=100, unit=" %",
                    bar_color="blue",
                    steps=[{'range':[0,60],'color':'#E8F5FF'}, {'range':[60,100],'color':'#CBE7FF'}]
                )
                st.plotly_chart(fig_h, use_container_width=True)

                if any(v is not None for v in st.session_state.log_hum) and len(st.session_state.log_time) > 1:
                    hum_y = [v if v is not None else None for v in st.session_state.log_hum]
                    fig_h_line = line_chart(
                        xs=st.session_state.log_time,
                        ys=hum_y,
                        name="Humidity (%)",
                        color="blue",
                        ytitle="%"
                    )
                    st.plotly_chart(fig_h_line, use_container_width=True)

    # ====== DETAIL ULTRASONIC ======
    elif mode == "detail" and title == "Ultrasonic":
        st.subheader("📡 Ultrasonic Radar")

        fig, ax = plt.subplots(figsize=(4,4))
        ax.set_aspect('equal')
        ax.set_xlim(-1.05, 1.25)
        ax.set_ylim(-1.1, 1.05)
        ax.axis('off')

        for rr in [0.25, 0.5, 0.75, 1.0]:
            circle = plt.Circle((0,0), rr, fill=False, color="0.6", linewidth=1)
            ax.add_patch(circle)
        ax.plot([-1,1],[0,0], linewidth=1, color="0.6")
        ax.plot([0,0],[-1,1], linewidth=1, color="0.6")

        if dist is not None:
            try:
                d = float(dist)
                d = 0 if d < 0 else (200 if d > 200 else d)
                rn = d/200.0
                ax.plot([0,0],[0,rn], linewidth=2, color="lime")
                blip = plt.Circle((0,rn), 0.04, color='yellow')
                ax.add_patch(blip)
                st.markdown(f"### Jarak: **{int(round(d))} cm**")
            except:
                st.markdown("### Jarak: -- cm")
        else:
            st.markdown("### Jarak: -- cm")

        st.pyplot(fig, clear_figure=True)

    # ====== DETAIL LDR: cerah (%) + ikon & status lampu ======
    elif mode == "detail" and title == "LDR + Relay":
        st.subheader("💡 LDR + Relay")

        # 1) Tentukan kondisi ambient (is_bright)
        is_bright = None
        if isinstance(ldr_pct, (int, float)):
            try:
                is_bright = float(ldr_pct) >= 60.0
            except:
                is_bright = None

        # 2) Estimasi lamp_on jika tak ada dari firmware (hanya saat di detail LDR)
        lamp_from_fw = isinstance(lamp_on, bool)
        if not lamp_from_fw and is_bright is not None:
            lamp_on_est = not is_bright  # gelap -> lampu ON
        else:
            lamp_on_est = lamp_on if lamp_from_fw else None

        # 3) Nilai cerah untuk gauge
        if isinstance(ldr_pct, (int, float)):
            cerah_val = max(0, min(100, int(ldr_pct)))
        elif is_bright is not None:
            cerah_val = 85 if is_bright else 15
        else:
            cerah_val = 0

        # 4) Ikon & warna mengikuti ambient (bukan relay)
        if is_bright is True:
            ikon_ambient = "💡"
            label_ambient = "Terang"
            warna_bar = "#fbbf24"
        elif is_bright is False:
            ikon_ambient = "💤"
            label_ambient = "Gelap"
            warna_bar = "#a3a3a3"
        else:
            ikon_ambient = "❔"
            label_ambient = "Ambient: --"
            warna_bar = "#9ca3af"

        # 5) Teks status lampu
        if lamp_from_fw:
            teks_lamp = "Lampu (relay): ON (gelap)" if lamp_on else "Lampu (relay): OFF (terang)"
            badge = ""
        else:
            if lamp_on_est is None:
                teks_lamp = "Lampu (relay): --"
                badge = ""
            else:
                teks_lamp = "Lampu (relay): ON (gelap)" if lamp_on_est else "Lampu (relay): OFF (terang)"
                badge = ""

        colA, colB = st.columns([2,1])
        with colA:
            fig_cerah = gauge(
                value=cerah_val, title="Cerah (ambient)", vmin=0, vmax=100, unit=" %",
                bar_color=warna_bar,
                steps=[{'range':[0,40],'color':'#1f2937'}, {'range':[40,70],'color':'#374151'}, {'range':[70,100],'color':'#4b5563'}]
            )
            st.plotly_chart(fig_cerah, use_container_width=True)

        with colB:
            st.markdown(
                f"""
                <div style="text-align:center;padding:16px;border:1px solid #2a3344;border-radius:14px;">
                  <div style="font-size:64px;line-height:1">{ikon_ambient}</div>
                  <div style="margin-top:8px;font-weight:600">{label_ambient}</div>
                  <div style="margin-top:6px;opacity:.75">Cerah: <b>{cerah_val} %</b></div>
                  <div style="margin-top:8px;opacity:.95">{teks_lamp}</div>
                </div>
                """, unsafe_allow_html=True
            )

    # ====== TAMBAHAN: DETAIL SENSOR WARNA (TCS3200) ======
    elif mode == "detail" and title == "Sensor Warna":
        # Render HANYA jika data valid -> cegah “nyangkut 255”
        valid_rgb = (
            isinstance(color_r, (int, float)) and isinstance(color_g, (int, float)) and isinstance(color_b, (int, float)) and
            0 <= int(color_r) <= 255 and 0 <= int(color_g) <= 255 and 0 <= int(color_b) <= 255
        )
        valid_hex = isinstance(color_hex, str) and len(color_hex) == 7 and color_hex.startswith("#")

        if valid_rgb and valid_hex:
            R = int(color_r); G = int(color_g); B = int(color_b); HEX = color_hex
            col1, col2 = st.columns([2,1])

            with col1:
                st.markdown(
                    f"""
                    <div style="border-radius:16px;border:1px solid #2a3344;overflow:hidden">
                      <div style="height:140px;background:{HEX};"></div>
                      <div style="padding:12px 14px;background:#0f172a">
                        <div style="font-weight:600">Swatch</div>
                        <div style="opacity:.85">HEX: <code>{HEX}</code></div>
                        <div style="opacity:.85">RGB: <code>{R}, {G}, {B}</code></div>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

            with col2:
                st.metric("R", R)
                st.metric("G", G)
                st.metric("B", B)
                st.code(f"{HEX}", language="text")
        # jika tidak valid: tidak render apa pun (no fallback, no text)

    # ====== TAMBAHAN BARU: DETAIL WATER ALERT (ikon hujan/cerah, status basah/kering) ======
    elif mode == "detail" and title == "Water Alert":
        # interpretasi state dari firmware
        state_txt = None
        wet_icon = "🌧️"
        dry_icon = "🌤️"

        if isinstance(water, bool):
            is_wet = water
            state_txt = "BASAH (Air terdeteksi)" if is_wet else "KERING (Aman)"
            icon_big = wet_icon if is_wet else dry_icon
            accent = "#0ea5e9" if is_wet else "#eab308"
            subnote = "LED47 ON saat basah. Buzzer 1x setiap perubahan basah/kering (di firmware)."
        else:
            icon_big = "❔"
            state_txt = "Status: --"
            accent = "#94a3b8"
            subnote = "Water state belum terbaca."

        st.markdown(
            f"""
            <div style="padding:16px;border:1px solid #2a3344;border-radius:14px;">
              <div style="font-size:72px;line-height:1;text-align:center">{icon_big}</div>
              <div style="text-align:center;margin-top:8px;font-weight:700;color:{accent}">{state_txt}</div>
              <div style="text-align:center;margin-top:6px;opacity:.85">{subnote}</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    # ====== TAMBAHAN BARU: DETAIL TANGKI KILANG (US → % level, tampil suhu & water) ======
    elif mode == "detail" and title == "Tangki Kilang":
        # Hitung persen dari jarak ultrasonic (sinkron dengan firmware)
        percent = None
        if isinstance(dist, (int, float)):
            try:
                d = float(dist)
                num = (TANK_D_EMPTY_CM - d)
                den = (TANK_D_EMPTY_CM - TANK_D_FULL_CM)
                frac = clamp01(num / (den if abs(den) > 1e-6 else 1.0))
                percent = int(round(frac * 100))
            except:
                percent = None

        # Status batas
        lvl60  = (percent is not None and percent >= 60)
        lvl100 = (percent is not None and percent >= 100)

        # Teks suhu
        suhu_txt = "-- C" if temp is None else f"{float(temp):.1f} C"

        # Water badge
        if isinstance(water, bool):
            wtxt = "WATER: BASAH" if water else "WATER: KERING"
            wcol = "#0ea5e9" if water else "#94a3b8"
        else:
            wtxt, wcol = "WATER: --", "#94a3b8"

        # Render tangki (bar vertikal)
        ptxt = "--%" if percent is None else f"{percent}%"
        fill_h = 0 if percent is None else max(0, min(100, percent))

        st.markdown(
            f"""
            <div style="display:flex;gap:16px;align-items:center">
              <div style="flex:1;border:1px solid #2a3344;border-radius:14px;padding:12px;">
                <div style="font-weight:700;margin-bottom:8px">Level Tangki</div>
                <div style="height:180px;display:flex;gap:18px;align-items:flex-end;justify-content:center">
                  <div style="width:80px;height:170px;border:2px solid #5b7286;border-radius:10px;position:relative;background:linear-gradient(180deg,#0b1b2a,#0a1420)">
                    <div style="position:absolute;left:8px;right:8px;bottom:8px;height:{fill_h*1.5}px;border-radius:8px;background:linear-gradient(180deg,#52b8f0,#0c78c6);"></div>
                  </div>
                </div>
                <div style="text-align:center;margin-top:8px;font-size:20px;font-weight:700">{ptxt}</div>
                <div style="display:flex;gap:10px;justify-content:center;margin-top:6px">
                  <span style="padding:4px 10px;border-radius:999px;border:1px solid #2a3344;opacity:{1.0 if lvl60 else 0.5}">≥60%</span>
                  <span style="padding:4px 10px;border-radius:999px;border:1px solid #2a3344;opacity:{1.0 if lvl100 else 0.5}">≥100% (≈1L)</span>
                </div>
              </div>
              <div style="width:220px;border:1px solid #2a3344;border-radius:14px;padding:12px;">
                <div style="font-weight:700;margin-bottom:10px">Info</div>
                <div style="margin-bottom:6px">Suhu: <b>{suhu_txt}</b></div>
                <div style="margin-bottom:6px;color:{wcol}"><b>{wtxt}</b></div>
                <div style="opacity:.8">LED Firmware: 47=water, 48=≥60%, 45=≥100%</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    # ====== TAMBAHAN BARU: DETAIL LDR + US + Water (Simulasi Gerbang Logika) ======
    elif mode == "detail" and title == "LDR + US + Water":
        # US active?
        usAct = False
        if isinstance(dist, (int, float)):
            try:
                usAct = float(dist) <= COMBO_US_THRESH_CM and float(dist) > 0
            except:
                usAct = False

        # LDR active? (gelap = aktif)
        ldrAct = None
        if isinstance(ldr_pct, (int, float)):
            try:
                ldrAct = float(ldr_pct) < 60.0
            except:
                ldrAct = None

        # Water active?
        wAct = water if isinstance(water, bool) else None

        # Count aktif
        act_count = sum([
            1 if usAct else 0,
            1 if (ldrAct is True) else 0,
            1 if (wAct is True) else 0
        ])

        # Badge helper
        def badge(label, active, color_on="#22c55e"):
            col = color_on if active else "#94a3b8"
            return f"<span style='padding:6px 10px;border-radius:999px;border:1px solid #2a3344;color:{col}'><b>{label}</b>: {'1' if active else '0'}</span>"

        b_us   = badge("US",   usAct)
        b_ldr  = badge("LDR",  (ldrAct is True), "#f59e0b")
        b_wat  = badge("Water",(wAct is True), "#0ea5e9")

        # Output rules (visualisasi)
        if act_count == 0:
            rule_txt = "0 aktif → Semua LED OFF, buzzer OFF"
            leds_txt = "LED: --"
            buz_txt  = "Buzzer: OFF"
        elif act_count == 1:
            # US→47, LDR→48, Water→45
            tgt = "US→47" if usAct else ("LDR→48" if (ldrAct is True) else "Water→45")
            rule_txt = "1 aktif → 1 LED sesuai sensor"
            leds_txt = f"LED: {tgt}"
            buz_txt  = "Buzzer: OFF"
        elif act_count == 2:
            rule_txt = "2 aktif → 2 LED + buzzer ON"
            which = []
            if usAct: which.append("47")
            if (ldrAct is True): which.append("48")
            if (wAct is True): which.append("45")
            leds_txt = "LED: " + ", ".join(which) if which else "LED: --"
            buz_txt  = "Buzzer: ON"
        else:
            rule_txt = "3 aktif → LED running 47→48→45"
            leds_txt = "LED: RUN 47→48→45"
            buz_txt  = "Buzzer: OFF"

        st.markdown(
            f"""
            <div style="padding:12px;border:1px solid #2a3344;border-radius:14px;">
              <div style="display:flex;gap:10px;justify-content:center;margin-bottom:10px">
                {b_us} {b_ldr} {b_wat}
              </div>
              <div style="text-align:center;margin:6px 0;font-weight:700">{rule_txt}</div>
              <div style="text-align:center;margin:2px 0">{leds_txt}</div>
              <div style="text-align:center;margin:2px 0">{buz_txt if False else buz_txt}</div>
              <div style="opacity:.8;text-align:center;margin-top:8px">Mapping LED (fw): US→47, LDR→48, Water→45</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    else:
        # tidak menampilkan pesan info apa pun
        pass
else:
    # tidak menampilkan pesan error apa pun
    pass

# ---------- Auto-refresh ----------
time.sleep(interval)
st.rerun()
