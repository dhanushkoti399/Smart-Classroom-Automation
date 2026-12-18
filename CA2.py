from machine import Pin, PWM, ADC
import dht
import time
import network
import socket
import json
WIFI_SSID = "Realme"
WIFI_PASS = "00000000"
IR1_PIN = 32
IR2_PIN = 33
LDR_PIN = 34
DHT_PIN = 4
LED_PIN = 25
L298N_ENA = 26
L298N_IN1 = 27
L298N_IN2 = 14
def set_pwm(pwm_obj, percent):
    if hasattr(pwm_obj, "duty_u16"):
        pwm_obj.duty_u16(int(percent * 65535 / 100))
    else:
        pwm_obj.duty(int(percent * 1023 / 100))
print("Initializing SmartClass System...")
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect(WIFI_SSID, WIFI_PASS)
print("Connecting to WiFi:", WIFI_SSID)
t_start = time.ticks_ms()
while not wlan.isconnected() and time.ticks_diff(time.ticks_ms(), t_start) < 15000:
    time.sleep_ms(500)
    print(".", end="")
print()
if wlan.isconnected():
    print("WiFi Connected! Open in browser: http://" + wlan.ifconfig()[0])
else:
    print("WiFi failed, running offline.")
server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", 80))
server.listen(2)
server.setblocking(False)
ir1 = Pin(IR1_PIN, Pin.IN, Pin.PULL_UP)
ir2 = Pin(IR2_PIN, Pin.IN, Pin.PULL_UP)
ldr = ADC(Pin(LDR_PIN))
ldr.atten(ADC.ATTN_11DB)
dht_sensor = dht.DHT11(Pin(DHT_PIN))
led_pwm = PWM(Pin(LED_PIN), freq=1000)
set_pwm(led_pwm, 0)
fan_pwm = PWM(Pin(L298N_ENA), freq=1000)
fan_in1 = Pin(L298N_IN1, Pin.OUT)
fan_in2 = Pin(L298N_IN2, Pin.OUT)
fan_in1.value(1)
fan_in2.value(0)
set_pwm(fan_pwm, 0)
student_count = 0
temperature = 0
ldr_raw = 0
light_status = "OFF"
fan_status = "OFF"
room_state = "EMPTY"
last_dht_read = time.ticks_add(time.ticks_ms(), -2000)
last_shell_print = 0
ir_state = None
ir_state_time = 0
IR_TIMEOUT_MS = 1500
LDR_BRIGHT_THRESH = 1200
LDR_DARK_THRESH = 2800
HTML_PAGE = """<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SmartClass Live</title>
<style>
body{font-family:Arial,sans-serif;background:#0f172a;color:#f8fafc;text-align:center;margin:0;padding:20px}
h1{color:#38bdf8;margin-bottom:5px}
.sub{color:#94a3b8;margin-bottom:20px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:15px;max-width:600px;margin:auto}
.card{background:#1e293b;padding:20px;border-radius:12px;box-shadow:0 4px 10px rgba(0,0,0,.3)}
.lbl{font-size:14px;color:#94a3b8;margin-bottom:8px}
.val{font-size:28px;font-weight:bold;color:#fff}
.badge{display:inline-block;padding:6px 14px;border-radius:20px;font-weight:bold;margin-bottom:20px;background:#334155}
</style>
</head>
<body>
<h1>SmartClass Live</h1>
<div class="sub">Intelligent Classroom Automation</div>
<div id="room" class="badge">EMPTY</div>
<div class="grid">
  <div class="card"><div class="lbl">Students</div><div id="cnt" class="val">0</div></div>
  <div class="card"><div class="lbl">Temperature</div><div id="tmp" class="val">0 C</div></div>
  <div class="card"><div class="lbl">Light</div><div id="lgt" class="val">OFF</div></div>
  <div class="card"><div class="lbl">Fan</div><div id="fan" class="val">OFF</div></div>
  <div class="card"><div class="lbl">LDR Raw</div><div id="ldr" class="val">0</div></div>
</div>
<script>
async function upd(){
  try{
    let r=await fetch('/data');
    let d=await r.json();
    document.getElementById('room').innerText=d.room;
    document.getElementById('cnt').innerText=d.count;
    document.getElementById('tmp').innerText=d.temp+' C';
    document.getElementById('lgt').innerText=d.light;
    document.getElementById('fan').innerText=d.fan;
    document.getElementById('ldr').innerText=d.ldr;
  }catch(e){}
}
setInterval(upd,1000);
upd();
</script>
</body>
</html>"""
def handle_web():
    try:
        conn, addr = server.accept()
    except OSError:
        return
    try:
        conn.settimeout(0.5)
        req = conn.recv(512)
        if b"GET /data" in req:
            payload = json.dumps({
                "room": room_state,
                "count": student_count,
                "temp": temperature,
                "ldr": ldr_raw,
                "light": light_status,
                "fan": fan_status
            })
            conn.sendall("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n" + payload)
        else:
            conn.sendall("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n" + HTML_PAGE)
    except OSError:
        pass
    finally:
        conn.close()
def update_student_count():
    global student_count, ir_state, ir_state_time
    now = time.ticks_ms()
    s1 = ir1.value() == 0
    s2 = ir2.value() == 0
    if ir_state is None:
        if s1 and not s2:
            ir_state = "WAIT_IR2"
            ir_state_time = now
        elif s2 and not s1:
            ir_state = "WAIT_IR1"
            ir_state_time = now
    elif ir_state == "WAIT_IR2":
        if s2:
            student_count += 1
            print(">> ENTRY detected | Student Count:", student_count)
            ir_state = None
            time.sleep_ms(300)
        elif time.ticks_diff(now, ir_state_time) > IR_TIMEOUT_MS:
            ir_state = None
    elif ir_state == "WAIT_IR1":
        if s1:
            if student_count > 0:
                student_count -= 1
            print("<< EXIT detected  | Student Count:", student_count)
            ir_state = None
            time.sleep_ms(300)
        elif time.ticks_diff(now, ir_state_time) > IR_TIMEOUT_MS:
            ir_state = None
def control_led(raw):
    if raw <= LDR_BRIGHT_THRESH:
        set_pwm(led_pwm, 0)
        return "OFF"
    elif raw <= LDR_DARK_THRESH:
        set_pwm(led_pwm, 50)
        return "MED"
    else:
        set_pwm(led_pwm, 100)
        return "MAX"
def control_fan(temp):
    if temp < 28:
        set_pwm(fan_pwm, 0)
        return "OFF"
    elif 28 <= temp < 30:
        set_pwm(fan_pwm, 40)
        return "LOW"
    elif 30 <= temp <= 33:
        set_pwm(fan_pwm, 70)
        return "MED"
    else:
        set_pwm(fan_pwm, 100)
        return "HIGH"
print("SmartClass Ready!")
while True:
    update_student_count()
    ldr_raw = ldr.read()
    now = time.ticks_ms()
    if time.ticks_diff(now, last_dht_read) >= 2000:
        try:
            dht_sensor.measure()
            temperature = dht_sensor.temperature()
        except OSError:
            print("DHT11 read error (keeping last temp)")
        last_dht_read = now
    if student_count == 0:
        set_pwm(led_pwm, 0)
        set_pwm(fan_pwm, 0)
        light_status = "OFF"
        fan_status = "OFF"
        room_state = "EMPTY"
    else:
        light_status = control_led(ldr_raw)
        fan_status = control_fan(temperature)
        room_state = "OCCUPIED"
    handle_web()
    if time.ticks_diff(now, last_shell_print) >= 2000:
        print("[{}] Students: {} | Temp: {}C | LDR: {} | Light: {} | Fan: {}".format(room_state, student_count, temperature, ldr_raw, light_status, fan_status))
        last_shell_print = now
    time.sleep_ms(50)

