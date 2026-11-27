# Sends an update of this app to the App Store through the App Store Connect API, from appstore/update.json
# and appstore/screenshots/. Run by .github/workflows/appstore-update.yml. Prints what it did, never the key.
# Steps: make the new version (or reuse it), fill in What's New, promotional text, keywords and subtitle,
# replace the screenshots, attach the newest build of that version, copy the review contact and notes from
# the version before, and (unless CHECK_ONLY is true) submit it for review.
import os, sys, glob, json, time, hashlib, jwt, requests
API = "https://api.appstoreconnect.apple.com"
U = json.load(open("appstore/update.json"))
EDITABLE = ("PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED")
def say(t):
    print(t)
    if os.environ.get("GITHUB_STEP_SUMMARY"): open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(t + "\n\n")
token = jwt.encode({"iss": os.environ["ASC_ISSUER_ID"].strip(), "iat": int(time.time()), "exp": int(time.time()) + 1100, "aud": "appstoreconnect-v1"},
                   os.environ["ASC_KEY_P8"].strip(), algorithm="ES256", headers={"kid": os.environ["ASC_KEY_ID"].strip(), "typ": "JWT"})
S = requests.Session(); S.headers.update({"Authorization": "Bearer " + token, "Content-Type": "application/json"})
def call(method, path, ok404=False, **kw):
    r = S.request(method, API + path, timeout=60, **kw)
    if ok404 and r.status_code == 404: return {}
    if r.status_code >= 400:
        errs = r.json().get("errors", []) if r.text.startswith("{") else []
        raise SystemExit(say(f"STOPPED: {method} {path.split('?')[0]} -> {r.status_code}: " + "; ".join((e.get("detail") or e.get("title", "")) for e in errs)[:1500]) or 1)
    return r.json() if r.text else {}
for k, cap in (("subtitle", 30), ("promotionalText", 170), ("keywords", 100), ("whatsNew", 4000)):
    if len(U[k]) > cap: raise SystemExit(say(f"STOPPED: {k} is {len(U[k])} characters, over {cap}") or 1)

APP = call("GET", f"/v1/apps?filter[bundleId]={U['bundle']}")["data"][0]["id"]
vers = call("GET", f"/v1/apps/{APP}/appStoreVersions?filter[platform]=IOS&limit=50")["data"]
live = [v for v in vers if v["attributes"]["appStoreState"] in ("READY_FOR_SALE", "READY_FOR_DISTRIBUTION")]
mine = [v for v in vers if v["attributes"]["versionString"] == U["version"]]
if mine: VER = mine[0]["id"]; state = mine[0]["attributes"]["appStoreState"]
else:
    v = call("POST", "/v1/appStoreVersions", json={"data": {"type": "appStoreVersions", "attributes": {"platform": "IOS", "versionString": U["version"], "releaseType": "AFTER_APPROVAL"},
             "relationships": {"app": {"data": {"type": "apps", "id": APP}}}}})["data"]
    VER = v["id"]; state = v["attributes"]["appStoreState"]
say(f"Version {U['version']}: {state}")
if state not in EDITABLE: raise SystemExit(say("Nothing to change: this version is already submitted or released.") or 0)

def en(path): return [l for l in call("GET", path)["data"] if l["attributes"]["locale"] == "en-US"][0]
loc = en(f"/v1/appStoreVersions/{VER}/appStoreVersionLocalizations")
call("PATCH", f"/v1/appStoreVersionLocalizations/{loc['id']}", json={"data": {"type": "appStoreVersionLocalizations", "id": loc["id"],
     "attributes": {"whatsNew": U["whatsNew"], "promotionalText": U["promotionalText"], "keywords": U["keywords"]}}})
say("OK: What's New, promotional text and keywords")
if live:  # promotional text can change on the live version right away, no review needed
    lloc = en(f"/v1/appStoreVersions/{live[0]['id']}/appStoreVersionLocalizations")
    call("PATCH", f"/v1/appStoreVersionLocalizations/{lloc['id']}", json={"data": {"type": "appStoreVersionLocalizations", "id": lloc["id"], "attributes": {"promotionalText": U["promotionalText"]}}})
    say("OK: promotional text on the live version too")
infos = call("GET", f"/v1/apps/{APP}/appInfos")["data"]
info = [i for i in infos if i["attributes"].get("appStoreState") not in ("READY_FOR_SALE", "READY_FOR_DISTRIBUTION")] or infos
iloc = en(f"/v1/appInfos/{info[0]['id']}/appInfoLocalizations")
call("PATCH", f"/v1/appInfoLocalizations/{iloc['id']}", json={"data": {"type": "appInfoLocalizations", "id": iloc["id"], "attributes": {"subtitle": U["subtitle"]}}})
say(f"OK: subtitle '{U['subtitle']}'")

# Screenshots: same display types as the live version
types = {"iphone": "APP_IPHONE_67", "ipad": "APP_IPAD_PRO_3GEN_129"}
if live:
    liveloc = en(f"/v1/appStoreVersions/{live[0]['id']}/appStoreVersionLocalizations")
    for s in call("GET", f"/v1/appStoreVersionLocalizations/{liveloc['id']}/appScreenshotSets")["data"]:
        t = s["attributes"]["screenshotDisplayType"]
        if t.startswith("APP_IPHONE"): types["iphone"] = t
        if t.startswith("APP_IPAD"): types["ipad"] = t
existing = {s["attributes"]["screenshotDisplayType"]: s["id"] for s in call("GET", f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets")["data"]}
for prefix, dtype in types.items():
    files = sorted(glob.glob(f"appstore/screenshots/{prefix}-*.png"))
    if dtype in existing:
        set_id = existing[dtype]
        for x in call("GET", f"/v1/appScreenshotSets/{set_id}/appScreenshots")["data"]: call("DELETE", f"/v1/appScreenshots/{x['id']}")
    else:
        set_id = call("POST", "/v1/appScreenshotSets", json={"data": {"type": "appScreenshotSets", "attributes": {"screenshotDisplayType": dtype},
                      "relationships": {"appStoreVersionLocalization": {"data": {"type": "appStoreVersionLocalizations", "id": loc["id"]}}}}})["data"]["id"]
    for f in files:
        data = open(f, "rb").read()
        res = call("POST", "/v1/appScreenshots", json={"data": {"type": "appScreenshots", "attributes": {"fileName": os.path.basename(f), "fileSize": len(data)},
                   "relationships": {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": set_id}}}}})["data"]
        for op in res["attributes"]["uploadOperations"]:
            r = requests.request(op["method"], op["url"], data=data[op["offset"]:op["offset"] + op["length"]], headers={h["name"]: h["value"] for h in op["requestHeaders"]}, timeout=120)
            if r.status_code >= 300: raise SystemExit(say(f"STOPPED: upload of {f} failed ({r.status_code})") or 1)
        call("PATCH", f"/v1/appScreenshots/{res['id']}", json={"data": {"type": "appScreenshots", "id": res["id"], "attributes": {"uploaded": True, "sourceFileChecksum": hashlib.md5(data).hexdigest()}}})
    say(f"OK: {len(files)} {prefix} screenshots as {dtype}")

# Newest processed build of this version
pre = call("GET", f"/v1/preReleaseVersions?filter[app]={APP}&filter[version]={U['version']}&filter[platform]=IOS")["data"]
builds = call("GET", f"/v1/builds?filter[preReleaseVersion]={pre[0]['id']}&filter[processingState]=VALID&sort=-uploadedDate&limit=1")["data"] if pre else []
if builds:
    call("PATCH", f"/v1/appStoreVersions/{VER}/relationships/build", json={"data": {"type": "builds", "id": builds[0]["id"]}})
    say(f"OK: build {builds[0]['attributes']['version']} attached")
else: say(f"MISSING: no processed build of version {U['version']} yet")

# Review contact and notes, copied from the version before
if live and not call("GET", f"/v1/appStoreVersions/{VER}/appStoreReviewDetail", ok404=True).get("data"):
    t = call("GET", f"/v1/appStoreVersions/{live[0]['id']}/appStoreReviewDetail")["data"]["attributes"]
    attrs = {k: t.get(k) for k in ("contactFirstName", "contactLastName", "contactPhone", "contactEmail", "notes")}; attrs["demoAccountRequired"] = False
    call("POST", "/v1/appStoreReviewDetails", json={"data": {"type": "appStoreReviewDetails", "attributes": attrs, "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": VER}}}}})
    say("OK: review contact and notes copied from the live version")
call("PATCH", f"/v1/appStoreVersions/{VER}", json={"data": {"type": "appStoreVersions", "id": VER, "attributes": {"releaseType": "AFTER_APPROVAL"}}})

if not builds: raise SystemExit(say("Not submitted: waiting for the build.") or 1)
if os.environ.get("CHECK_ONLY") == "true": raise SystemExit(say("Check only: everything is in place, not submitted.") or 0)
time.sleep(15)  # let Apple finish with the screenshots
subs = call("GET", f"/v1/reviewSubmissions?filter[app]={APP}&filter[state]=READY_FOR_REVIEW,UNRESOLVED_ISSUES")["data"]
sub = subs[0]["id"] if subs else call("POST", "/v1/reviewSubmissions", json={"data": {"type": "reviewSubmissions", "attributes": {"platform": "IOS"},
      "relationships": {"app": {"data": {"type": "apps", "id": APP}}}}})["data"]["id"]
if not call("GET", f"/v1/reviewSubmissions/{sub}/items")["data"]:
    call("POST", "/v1/reviewSubmissionItems", json={"data": {"type": "reviewSubmissionItems", "relationships": {
         "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sub}}, "appStoreVersion": {"data": {"type": "appStoreVersions", "id": VER}}}}})
r = call("PATCH", f"/v1/reviewSubmissions/{sub}", json={"data": {"type": "reviewSubmissions", "id": sub, "attributes": {"submitted": True}}})
time.sleep(5)
say(f"SUBMITTED version {U['version']}: " + call("GET", f"/v1/appStoreVersions/{VER}")["data"]["attributes"]["appStoreState"])
