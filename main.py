import math
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox
from datetime import datetime, date, time, timedelta
from zoneinfo import ZoneInfo
import threading, socket, struct, time as time_module, json, os, sys
from pathlib import Path

APP_NAME = "ROOBILLION Trading Clock"
APP_DIR = Path(os.getenv("APPDATA", str(Path.home()))) / "ROOBILLION" / "TradingClock"
APP_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = APP_DIR / "settings.json"
DEFAULTS = {
    "timezone": "Asia/Tehran",
    "always_on_top": True,
    "digital": True,
    "widget_size": "standard",
    "sessions": [
        {"name": "Sydney", "timezone": "Australia/Sydney", "open": "08:00", "close": "17:00", "color": "#e6a23c", "enabled": True},
        {"name": "Tokyo", "timezone": "Asia/Tokyo", "open": "09:00", "close": "18:00", "color": "#38a6a5", "enabled": True},
        {"name": "London", "timezone": "Europe/London", "open": "08:00", "close": "16:30", "color": "#4b8bd8", "enabled": True},
        {"name": "New York", "timezone": "America/New_York", "open": "08:00", "close": "17:00", "color": "#d66a6a", "enabled": True},
    ]
}

def resource_path(relative):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / relative

def load_config():
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        merged = DEFAULTS.copy()
        merged.update(data)
        if not isinstance(merged.get("sessions"), list):
            merged["sessions"] = DEFAULTS["sessions"].copy()
        return merged
    except Exception:
        return json.loads(json.dumps(DEFAULTS))

def save_config(config):
    CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

def parse_hhmm(value):
    h, m = map(int, value.split(":"))
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("Time must be HH:MM (00:00–23:59)")
    return h * 60 + m

def ntp_query():
    # Returns an app-only clock offset in seconds. Does not change Windows time.
    packet = b"\x1b" + 47 * b"\0"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2.5)
        t0 = time_module.time()
        sock.sendto(packet, ("pool.ntp.org", 123))
        data, _ = sock.recvfrom(48)
        t1 = time_module.time()
    if len(data) < 48:
        raise RuntimeError("Invalid NTP response")
    seconds, fraction = struct.unpack("!II", data[40:48])
    server_time = seconds - 2208988800 + fraction / 2**32
    return server_time - ((t0 + t1) / 2)

class SessionDialog(tk.Toplevel):
    def __init__(self, parent, session=None):
        super().__init__(parent)
        self.title("Session settings")
        self.resizable(False, False)
        self.result = None
        s = session or {"name":"New session","timezone":"Europe/London","open":"08:00","close":"17:00","color":"#4b8bd8","enabled":True}
        self.vars = {k: tk.StringVar(value=str(s.get(k, ""))) for k in ("name","timezone","open","close","color")}
        self.enabled = tk.BooleanVar(value=bool(s.get("enabled", True)))
        frame = ttk.Frame(self, padding=14); frame.grid(sticky="nsew")
        fields = [("Name","name"),("IANA timezone","timezone"),("Open (HH:MM)","open"),("Close (HH:MM)","close")]
        for r,(label,key) in enumerate(fields):
            ttk.Label(frame,text=label).grid(row=r,column=0,sticky="w",pady=5)
            ttk.Entry(frame,textvariable=self.vars[key],width=29).grid(row=r,column=1,sticky="ew",pady=5)
        ttk.Label(frame,text="Color").grid(row=4,column=0,sticky="w",pady=5)
        colorrow = ttk.Frame(frame); colorrow.grid(row=4,column=1,sticky="ew")
        self.swatch = tk.Label(colorrow,textvariable=self.vars["color"],bg=self.vars["color"].get(),width=14)
        self.swatch.pack(side="left")
        ttk.Button(colorrow,text="Choose…",command=self.choose_color).pack(side="left",padx=8)
        ttk.Checkbutton(frame,text="Enabled",variable=self.enabled).grid(row=5,column=1,sticky="w",pady=5)
        buttons=ttk.Frame(frame); buttons.grid(row=6,column=0,columnspan=2,sticky="e",pady=(10,0))
        ttk.Button(buttons,text="Cancel",command=self.destroy).pack(side="right",padx=4)
        ttk.Button(buttons,text="Save",command=self.save).pack(side="right",padx=4)
        self.transient(parent); self.grab_set()
    def choose_color(self):
        chosen=colorchooser.askcolor(self.vars["color"].get(), parent=self)[1]
        if chosen:
            self.vars["color"].set(chosen); self.swatch.configure(bg=chosen)
    def save(self):
        try:
            ZoneInfo(self.vars["timezone"].get().strip())
            parse_hhmm(self.vars["open"].get().strip()); parse_hhmm(self.vars["close"].get().strip())
            if not self.vars["name"].get().strip(): raise ValueError("Enter a session name.")
            self.result={k:v.get().strip() for k,v in self.vars.items()}
            self.result["enabled"]=self.enabled.get()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Invalid session",str(e),parent=self)

class TradingClockApp:
    def __init__(self, root):
        self.root=root
        self.cfg=load_config()
        self.offset=0.0
        self.ntp_status="System clock"
        self.widget=None
        self.drag_data=None
        self.root.title(APP_NAME)
        self.root.geometry("760x590")
        self.root.minsize(650,500)
        self.root.configure(bg="#101722")
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_widget)
        self.apply_icon(self.root)
        self.build_ui()
        self.apply_topmost()
        self.refresh()
        self.sync_ntp(silent=True)

    def apply_icon(self, window):
        try: window.iconbitmap(str(resource_path("roobillion_clock.ico")))
        except Exception: pass

    def now(self):
        return datetime.fromtimestamp(time_module.time()+self.offset, ZoneInfo(self.cfg["timezone"]))

    def build_ui(self):
        style=ttk.Style()
        try: style.theme_use("clam")
        except Exception: pass
        style.configure("TNotebook",background="#101722",borderwidth=0)
        style.configure("TNotebook.Tab",padding=(16,8),background="#202d3d",foreground="#dbe5ef")
        style.map("TNotebook.Tab",background=[("selected","#34465c")])
        style.configure("TButton",padding=6)
        header=tk.Frame(self.root,bg="#101722"); header.pack(fill="x",padx=22,pady=(18,8))
        tk.Label(header,text="ROOBILLION",font=("Segoe UI",18,"bold"),fg="#e7a744",bg="#101722").pack(side="left")
        tk.Label(header,text="TRADING CLOCK",font=("Segoe UI",11,"bold"),fg="#dce5ef",bg="#101722").pack(side="left",padx=12,pady=(5,0))
        tk.Label(header,text="Created by ROOBILLION",font=("Segoe UI",9),fg="#8293a8",bg="#101722").pack(side="right",pady=8)
        self.notebook=ttk.Notebook(self.root); self.notebook.pack(fill="both",expand=True,padx=18,pady=8)
        self.dashboard=tk.Frame(self.notebook,bg="#141f2d")
        self.sessions_tab=tk.Frame(self.notebook,bg="#141f2d")
        self.settings_tab=tk.Frame(self.notebook,bg="#141f2d")
        self.notebook.add(self.dashboard,text="Dashboard")
        self.notebook.add(self.sessions_tab,text="Sessions")
        self.notebook.add(self.settings_tab,text="Settings")
        self.build_dashboard(); self.build_sessions(); self.build_settings()
        self.footer=tk.Label(self.root,text="Floating clock stays available when this window is minimized or closed.",bg="#101722",fg="#718399",font=("Segoe UI",8))
        self.footer.pack(fill="x",padx=22,pady=(0,12))

    def build_dashboard(self):
        top=tk.Frame(self.dashboard,bg="#141f2d"); top.pack(fill="x",padx=20,pady=18)
        self.big_time=tk.Label(top,text="--:--:--",font=("Segoe UI",29,"bold"),fg="#f0f4f8",bg="#141f2d")
        self.big_time.pack(side="left")
        self.date_label=tk.Label(top,text="",font=("Segoe UI",10),fg="#9eafc2",bg="#141f2d")
        self.date_label.pack(side="left",padx=16,pady=(14,0))
        self.clock_canvas=tk.Canvas(self.dashboard,width=300,height=300,bg="#141f2d",highlightthickness=0)
        self.clock_canvas.pack(pady=(0,12))
        row=tk.Frame(self.dashboard,bg="#141f2d"); row.pack(fill="x",padx=20,pady=4)
        ttk.Button(row,text="Open floating widget",command=self.show_widget).pack(side="left")
        ttk.Button(row,text="Sync internet time",command=self.sync_ntp).pack(side="left",padx=8)
        self.status_label=tk.Label(row,text=self.ntp_status,bg="#141f2d",fg="#8fa2b8",font=("Segoe UI",9))
        self.status_label.pack(side="right")

    def build_sessions(self):
        intro=tk.Label(self.sessions_tab,text="Market sessions · times are defined in each market’s own timezone",bg="#141f2d",fg="#b7c5d5",font=("Segoe UI",10))
        intro.pack(anchor="w",padx=18,pady=(18,10))
        self.session_list=tk.Frame(self.sessions_tab,bg="#141f2d"); self.session_list.pack(fill="both",expand=True,padx=18)
        buttons=tk.Frame(self.sessions_tab,bg="#141f2d"); buttons.pack(fill="x",padx=18,pady=12)
        ttk.Button(buttons,text="Add session",command=self.add_session).pack(side="left")
        ttk.Button(buttons,text="Edit selected",command=self.edit_session).pack(side="left",padx=6)
        ttk.Button(buttons,text="Delete selected",command=self.delete_session).pack(side="left")
        ttk.Button(buttons,text="Move up",command=lambda:self.move_session(-1)).pack(side="right")
        ttk.Button(buttons,text="Move down",command=lambda:self.move_session(1)).pack(side="right",padx=6)
        self.selected_session=None
        self.render_sessions()

    def render_sessions(self):
        for w in self.session_list.winfo_children(): w.destroy()
        self.session_rows=[]
        now_utc=datetime.now(ZoneInfo("UTC"))
        for i,s in enumerate(self.cfg["sessions"]):
            active=self.session_is_active(s,now_utc)
            row=tk.Frame(self.session_list,bg="#1d2a39",highlightthickness=1,highlightbackground="#314257")
            row.pack(fill="x",pady=4)
            dot=tk.Label(row,text="●",fg=s.get("color","#aaa"),bg="#1d2a39",font=("Segoe UI",15)); dot.pack(side="left",padx=12,pady=7)
            txt=f'{s["name"]}   {s["open"]}–{s["close"]}   {s["timezone"]}'
            label=tk.Label(row,text=txt,fg="#edf3f8",bg="#1d2a39",font=("Segoe UI",10),anchor="w")
            label.pack(side="left",fill="x",expand=True)
            state=tk.Label(row,text="OPEN" if active else "CLOSED",fg="#68d39b" if active else "#8796a8",bg="#1d2a39",font=("Segoe UI",9,"bold"))
            state.pack(side="right",padx=14)
            for widget in (row,dot,label,state):
                widget.bind("<Button-1>",lambda e,idx=i:self.select_session(idx))
            self.session_rows.append(row)
        self.selected_session=None

    def select_session(self,idx):
        self.selected_session=idx
        for i,row in enumerate(self.session_rows):
            row.configure(highlightbackground="#e7a744" if i==idx else "#314257",highlightthickness=2 if i==idx else 1)

    def add_session(self):
        dlg=SessionDialog(self.root); self.root.wait_window(dlg)
        if dlg.result:
            self.cfg["sessions"].append(dlg.result); self.persist(); self.render_sessions()

    def edit_session(self):
        i=self.selected_session
        if i is None: messagebox.showinfo("Select session","Select a session first."); return
        dlg=SessionDialog(self.root,self.cfg["sessions"][i]); self.root.wait_window(dlg)
        if dlg.result: self.cfg["sessions"][i]=dlg.result; self.persist(); self.render_sessions()

    def delete_session(self):
        i=self.selected_session
        if i is None: return
        if messagebox.askyesno("Delete session","Delete the selected session?"):
            del self.cfg["sessions"][i]; self.persist(); self.render_sessions()

    def move_session(self,step):
        i=self.selected_session
        if i is None: return
        j=i+step
        if 0<=j<len(self.cfg["sessions"]):
            a=self.cfg["sessions"]; a[i],a[j]=a[j],a[i]; self.persist(); self.render_sessions(); self.select_session(j)

    def build_settings(self):
        f=tk.Frame(self.settings_tab,bg="#141f2d"); f.pack(fill="both",expand=True,padx=22,pady=22)
        tk.Label(f,text="Clock timezone (IANA)",bg="#141f2d",fg="#dce5ef").grid(row=0,column=0,sticky="w",pady=9)
        self.tz_var=tk.StringVar(value=self.cfg["timezone"])
        ttk.Entry(f,textvariable=self.tz_var,width=34).grid(row=0,column=1,sticky="w",padx=12)
        ttk.Label(f,text="Examples: Asia/Tehran · Europe/Berlin · America/New_York").grid(row=1,column=1,sticky="w",padx=12)
        self.top_var=tk.BooleanVar(value=self.cfg["always_on_top"])
        ttk.Checkbutton(f,text="Keep floating widget always on top",variable=self.top_var).grid(row=2,column=1,sticky="w",pady=12)
        self.digital_var=tk.BooleanVar(value=self.cfg["digital"])
        ttk.Checkbutton(f,text="Show digital time on floating widget",variable=self.digital_var).grid(row=3,column=1,sticky="w",pady=8)
        tk.Label(f,text="Floating widget size",bg="#141f2d",fg="#dce5ef").grid(row=4,column=0,sticky="w",pady=9)
        self.size_var=tk.StringVar(value=self.cfg["widget_size"])
        ttk.Combobox(f,textvariable=self.size_var,values=["small","standard","large"],state="readonly",width=31).grid(row=4,column=1,sticky="w",padx=12)
        ttk.Button(f,text="Save settings",command=self.save_settings).grid(row=5,column=1,sticky="w",pady=20)
        tk.Label(f,text="Timezone uses IANA names. Daylight-saving changes are handled automatically.",bg="#141f2d",fg="#8fa2b8",wraplength=460,justify="left").grid(row=6,column=1,sticky="w")

    def save_settings(self):
        try: ZoneInfo(self.tz_var.get().strip())
        except Exception as e: messagebox.showerror("Timezone",f"Unknown timezone: {e}"); return
        self.cfg["timezone"]=self.tz_var.get().strip()
        self.cfg["always_on_top"]=self.top_var.get()
        self.cfg["digital"]=self.digital_var.get()
        self.cfg["widget_size"]=self.size_var.get()
        self.persist(); self.apply_topmost()
        if self.widget: self.widget.destroy(); self.widget=None; self.show_widget()
        messagebox.showinfo("Saved","Settings saved.")

    def persist(self):
        save_config(self.cfg)

    def apply_topmost(self):
        if self.widget:
            self.widget.attributes("-topmost",bool(self.cfg["always_on_top"]))

    def session_intervals(self,s,utc_now):
        """Build nearby city-local date intervals in UTC, including overnight sessions."""
        zone=ZoneInfo(s["timezone"])
        city_now=utc_now.astimezone(zone)
        start_min=parse_hhmm(s["open"]); end_min=parse_hhmm(s["close"])
        intervals=[]
        for delta in (-1,0,1):
            d=city_now.date()+timedelta(days=delta)
            start=datetime.combine(d,time(start_min//60,start_min%60),tzinfo=zone)
            end_date=d+(timedelta(days=1) if end_min<=start_min else timedelta())
            end=datetime.combine(end_date,time(end_min//60,end_min%60),tzinfo=zone)
            intervals.append((start.astimezone(ZoneInfo("UTC")),end.astimezone(ZoneInfo("UTC"))))
        return intervals

    def session_is_active(self,s,utc_now):
        if not s.get("enabled",True): return False
        return any(a<=utc_now<b for a,b in self.session_intervals(s,utc_now))

    def draw_clock(self,canvas,size,widget=False):
        canvas.delete("all")
        cx=cy=size/2
        radius=size*0.405
        canvas.create_oval(cx-radius,cy-radius,cx+radius,cy+radius,fill="#0b1420",outline="#d49a3b",width=max(2,size/120))
        # Tick marks for 24 hours: every hour, longer at 00/06/12/18
        for hour in range(24):
            ang=math.radians(hour*15-90)
            major=hour%6==0
            r1=radius*(0.88 if major else 0.93)
            r2=radius*0.985
            x1,y1=cx+r1*math.cos(ang),cy+r1*math.sin(ang)
            x2,y2=cx+r2*math.cos(ang),cy+r2*math.sin(ang)
            canvas.create_line(x1,y1,x2,y2,fill="#e8b65f" if major else "#607287",width=2 if major else 1)
            if major:
                tx,ty=cx+radius*0.77*math.cos(ang),cy+radius*0.77*math.sin(ang)
                canvas.create_text(tx,ty,text=f"{hour:02d}",fill="#dce5ef",font=("Segoe UI",max(7,int(size/31)),"bold"))
        # Session arcs mapped onto selected timezone's local 24-hour wall clock.
        now_utc=datetime.now(ZoneInfo("UTC"))
        local_now=now_utc.astimezone(ZoneInfo(self.cfg["timezone"]))
        day_start=datetime.combine(local_now.date(),time(0,0),tzinfo=ZoneInfo(self.cfg["timezone"]))
        day_end=day_start+timedelta(days=1)
        for idx,s in enumerate(self.cfg["sessions"]):
            if not s.get("enabled",True): continue
            zone=ZoneInfo(s["timezone"])
            city_date=now_utc.astimezone(zone).date()
            color=s.get("color","#4b8bd8")
            for delta in (-1,0,1):
                d=city_date+timedelta(days=delta)
                om=parse_hhmm(s["open"]); cm=parse_hhmm(s["close"])
                st=datetime.combine(d,time(om//60,om%60),tzinfo=zone)
                edate=d+(timedelta(days=1) if cm<=om else timedelta())
                en=datetime.combine(edate,time(cm//60,cm%60),tzinfo=zone)
                a=max(st.astimezone(ZoneInfo("UTC")),day_start.astimezone(ZoneInfo("UTC")))
                b=min(en.astimezone(ZoneInfo("UTC")),day_end.astimezone(ZoneInfo("UTC")))
                if b<=a: continue
                a_local=a.astimezone(ZoneInfo(self.cfg["timezone"]))
                b_local=b.astimezone(ZoneInfo(self.cfg["timezone"]))
                start_m=a_local.hour*60+a_local.minute+a_local.second/60
                end_m=b_local.hour*60+b_local.minute+b_local.second/60
                extent=(end_m-start_m)*0.25
                start_angle=start_m*0.25-90
                # Concentric arcs; canvas uses degrees counterclockwise, so negate extent.
                ring_r=radius*(0.69-idx*0.065)
                if ring_r<radius*0.35: ring_r=radius*0.35
                active=self.session_is_active(s,now_utc)
                canvas.create_arc(cx-ring_r,cy-ring_r,cx+ring_r,cy+ring_r,start=start_angle,extent=-extent,style="arc",outline=color if active else "#465466",width=max(3,int(size/55)))
        # Hands: 24h hour hand, minute hand, second hand
        minutes=local_now.hour*60+local_now.minute+local_now.second/60
        angle=math.radians(minutes*0.25-90)
        hx,hy=cx+radius*0.53*math.cos(angle),cy+radius*0.53*math.sin(angle)
        canvas.create_line(cx,cy,hx,hy,fill="#f0b44f",width=max(3,int(size/65)),capstyle="round")
        ma=math.radians(local_now.minute*6+local_now.second*0.1-90)
        mx,my=cx+radius*0.72*math.cos(ma),cy+radius*0.72*math.sin(ma)
        canvas.create_line(cx,cy,mx,my,fill="#edf2f7",width=max(2,int(size/95)),capstyle="round")
        canvas.create_oval(cx-4,cy-4,cx+4,cy+4,fill="#f0b44f",outline="")
        if widget and self.cfg.get("digital",True):
            canvas.create_text(cx,cy+radius*0.42,text=local_now.strftime("%H:%M:%S"),fill="#dce5ef",font=("Segoe UI",max(8,int(size/28)),"bold"))

    def refresh(self):
        if not self.root.winfo_exists(): return
        n=self.now()
        self.big_time.configure(text=n.strftime("%H:%M:%S"))
        self.date_label.configure(text=n.strftime("%A, %d %B %Y")+"\n"+self.cfg["timezone"])
        self.status_label.configure(text=self.ntp_status)
        self.draw_clock(self.clock_canvas,300)
        if hasattr(self,"session_list"): self.render_sessions()
        if self.widget and self.widget.winfo_exists():
            self.draw_clock(self.widget_canvas,self.widget_size)
            self.widget_time.configure(text=n.strftime("%H:%M:%S") if self.cfg.get("digital",True) else "")
            self.widget_zone.configure(text=self.cfg["timezone"])
        self.root.after(1000,self.refresh)

    def sync_ntp(self,silent=False):
        self.ntp_status="Checking internet time…"
        if hasattr(self,"status_label"): self.status_label.configure(text=self.ntp_status)
        def worker():
            try:
                offset=ntp_query()
                self.root.after(0,lambda:self.set_ntp(offset))
            except Exception as e:
                self.root.after(0,lambda:self.ntp_failed(str(e),silent))
        threading.Thread(target=worker,daemon=True).start()

    def set_ntp(self,offset):
        self.offset=offset
        self.ntp_status=f"Internet time synced · app offset {offset:+.3f}s"
        if hasattr(self,"status_label"): self.status_label.configure(text=self.ntp_status)

    def ntp_failed(self,error,silent):
        self.ntp_status="NTP unavailable · using system clock"
        if hasattr(self,"status_label"): self.status_label.configure(text=self.ntp_status)
        if not silent: messagebox.showwarning("Time sync",f"Could not sync internet time.\nUsing your system clock.\n\n{error}")

    def show_widget(self):
        if self.widget and self.widget.winfo_exists():
            self.widget.deiconify(); self.widget.lift(); return
        sizes={"small":190,"standard":250,"large":330}
        self.widget_size=sizes.get(self.cfg["widget_size"],250)
        w=self.widget=tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost",bool(self.cfg["always_on_top"]))
        w.configure(bg="#0b1420")
        w.geometry(f"{self.widget_size}x{self.widget_size+42}+80+80")
        self.apply_icon(w)
        bar=tk.Frame(w,bg="#182638",height=24); bar.pack(fill="x")
        tk.Label(bar,text="ROOBILLION",bg="#182638",fg="#e7a744",font=("Segoe UI",8,"bold")).pack(side="left",padx=8)
        tk.Button(bar,text="×",command=self.hide_widget,bg="#182638",fg="#dce5ef",bd=0,activebackground="#a34d4d").pack(side="right",padx=5)
        bar.bind("<ButtonPress-1>",self.drag_start); bar.bind("<B1-Motion>",self.drag_move)
        for child in bar.winfo_children():
            child.bind("<ButtonPress-1>",self.drag_start); child.bind("<B1-Motion>",self.drag_move)
        self.widget_canvas=tk.Canvas(w,width=self.widget_size,height=self.widget_size,bg="#0b1420",highlightthickness=0)
        self.widget_canvas.pack()
        self.widget_time=tk.Label(w,text="",bg="#0b1420",fg="#dce5ef",font=("Segoe UI",10,"bold")); self.widget_time.pack()
        self.widget_zone=tk.Label(w,text=self.cfg["timezone"],bg="#0b1420",fg="#8194aa",font=("Segoe UI",7)); self.widget_zone.pack()
        self.widget.bind("<Double-Button-1>",lambda e:self.restore_main())
        self.widget_canvas.bind("<Double-Button-1>",lambda e:self.restore_main())
        self.widget.bind("<Button-3>",self.widget_menu)
        self.widget_canvas.bind("<Button-3>",self.widget_menu)
        self.draw_clock(self.widget_canvas,self.widget_size,True)

    def drag_start(self,event):
        self.drag_data=(event.x_root-self.widget.winfo_x(),event.y_root-self.widget.winfo_y())
    def drag_move(self,event):
        if self.drag_data:
            x=event.x_root-self.drag_data[0]; y=event.y_root-self.drag_data[1]
            self.widget.geometry(f"+{x}+{y}")
    def widget_menu(self,event):
        menu=tk.Menu(self.widget,tearoff=0)
        menu.add_command(label="Open control panel",command=self.restore_main)
        menu.add_command(label="Sync internet time",command=self.sync_ntp)
        menu.add_separator(); menu.add_command(label="Hide widget",command=self.hide_widget)
        menu.add_command(label="Exit",command=self.exit_app)
        menu.tk_popup(event.x_root,event.y_root)
    def hide_widget(self):
        if self.widget: self.widget.destroy(); self.widget=None
    def hide_to_widget(self):
        self.root.withdraw()
        self.show_widget()
    def restore_main(self):
        self.root.deiconify(); self.root.lift()
    def exit_app(self):
        self.hide_widget(); self.root.destroy()

if __name__=="__main__":
    root=tk.Tk()
    app=TradingClockApp(root)
    root.mainloop()
