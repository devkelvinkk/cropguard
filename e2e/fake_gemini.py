import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
MODE = {"m": "high_tuta"}
ANS = {
 "high_tuta": {"subject":"plant_leaf","label_id":"tomato_tuta_absoluta","confidence":"high","visible_symptoms":["winding mines in leaf","small dark frass"],"alternative_label_ids":[]},
 "medium_tuta": {"subject":"plant_leaf","label_id":"tomato_tuta_absoluta","confidence":"medium","visible_symptoms":["blotchy leaf damage"],"alternative_label_ids":["tomato_early_blight"]},
 "high_blight": {"subject":"plant_leaf","label_id":"tomato_early_blight","confidence":"high","visible_symptoms":["ringed brown spots"],"alternative_label_ids":[]},
 "none": {"subject":"other","label_id":"none","confidence":"low","visible_symptoms":[],"alternative_label_ids":[]},
}
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path.startswith("/set/"):
            MODE["m"]=self.path.split("/")[2]; self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def do_POST(self):
        n=int(self.headers.get("content-length",0)); body=json.loads(self.rfile.read(n))
        assert self.headers.get("x-goog-api-key")=="test-key"
        parts=body["contents"][0]["parts"]
        if len(parts)==1:   # text-only requests
            q=parts[0]["text"].lower()
            sysm=json.dumps(body.get("systemInstruction",{})).lower()
            if "translator for a farming" in sysm:
                lines=parts[0]["text"].split(chr(10))[1:]
                ans={"translations":["[SW] "+l.split(". ",1)[1] for l in lines]}
            elif "into english" in sysm:
                ans={"english":"how do I dry my grains safely to prevent rotting"}
            elif "agricultural advisor" in sysm:
                if "capital of france" in q: ans={"farming_question":False,"answer":"","certainty":"low"}
                else: ans={"farming_question":True,"answer":"Sheep limping is often caused by foot problems. Check and clean the hooves and keep the pen dry.","certainty":"medium","uncertainty_note":"Confirm the cause with a veterinarian."}
            else:
                assert "source passages" in q and "[s1]" in q
                if "turmeric" in q:
                    ans={"answerable":True,"answer":"Earth up the turmeric crop 60 days after planting.","gaps":"The source does not mention October and is written for Kerala, India, not Kenya.","source_ids":["S1"]}
                elif "dry" in q:
                    ans={"answerable":True,"answer":"Spread grain on a hard, dry surface off the ground and stir often. Cover it before rain.","gaps":"","source_ids":["S1","S2"]}
                else:
                    ans={"answerable":False,"answer":"","source_ids":[]}
            d=json.dumps({"candidates":[{"content":{"parts":[{"text":json.dumps(ans)}]}}]}).encode()
            self.send_response(200); self.send_header("content-type","application/json"); self.end_headers(); self.wfile.write(d); return
        assert parts[1]["inlineData"]["mimeType"]=="image/jpeg"
        if MODE["m"]=="429":
            self.send_response(429); self.send_header("content-type","application/json"); self.end_headers(); self.wfile.write(b"{}"); return
        out={"candidates":[{"content":{"parts":[{"text":json.dumps(ANS[MODE["m"]])}]}}]}
        d=json.dumps(out).encode(); self.send_response(200); self.send_header("content-type","application/json"); self.end_headers(); self.wfile.write(d)
HTTPServer(("127.0.0.1",9100),H).serve_forever()
