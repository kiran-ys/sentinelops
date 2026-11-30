"""Simple load generator. `--drift` sends ambiguous text to trigger drift alert."""
import argparse
import concurrent.futures as cf
import json
import random
import urllib.request

GOOD = ["I love this, it is great", "terrible and broken, I hate it", "excellent fast service", "worst purchase ever"]
DRIFT = ["the meeting is on tuesday", "blue table chair window", "quantum lettuce protocol", "seven", "ok"]

def hit(url, text):
    req = urllib.request.Request(url + "/predict", data=json.dumps({"text": text}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=5))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8088")
    p.add_argument("-n", type=int, default=500)
    p.add_argument("--drift", action="store_true")
    a = p.parse_args()
    pool = DRIFT if a.drift else GOOD
    with cf.ThreadPoolExecutor(20) as ex:
        res = list(ex.map(lambda _: hit(a.url, random.choice(pool)), range(a.n)))
    avg = sum(r["confidence"] for r in res) / len(res)
    print(f"sent {len(res)} requests, avg confidence {avg:.3f}")
