#!/usr/bin/env python3
"""Testar Rangordna mot en påhittad lista "top xx 2026" (12 låtar) med riktig flytt-logik i Spotify-stil.
En "smak" (dold facitordning) väljer vinnare. Kollar att listan i Spotify till slut står i facitordning,
att Ångra och Inte aktuell fungerar, att en ny låt placeras, och att läget läses från beskrivningen vid omstart.
Användning: python3 dev/rank_test.py  -> skärmdumpar i /tmp/hyllan-rank/"""
import json, asyncio, os, shutil, random
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = '/tmp/hyllan-rank'; os.makedirs(OUT, exist_ok=True)
shutil.copy(os.path.join(ROOT, 'index.html'), OUT + '/index.html')
open(OUT + '/config.js', 'w').write("window.HYLLAN_CONFIG={lastfmKey:'TEST'};")
COLORS = ['c96', '69c', '9c6', 'c69', '6c9', '96c', 'a55', '5a5', '55a', 'aa5', '5aa', 'a5a', '777', 'b84']
def img(c): return [{"url": f"data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><rect width='300' height='300' fill='%23{c}'/></svg>", "width": 300, "height": 300}]
def trk(i):
    a = {"id": f"al{i}", "uri": f"spotify:album:al{i}", "name": f"Singel {i}", "album_type": "single", "total_tracks": 1, "release_date": "2026-03-01",
         "images": img(COLORS[i % len(COLORS)]), "artists": [{"id": f"ar{i}".ljust(22, '0'), "name": f"Artist {i}"}]}
    return {"added_at": "2026-05-01T00:00:00Z", "item": {"id": f"t{i}", "uri": f"spotify:track:t{i}", "name": f"Låt nummer {i}", "type": "track",
            "duration_ms": 200000, "track_number": 1, "disc_number": 1, "album": a, "artists": a["artists"]}}
TOP = [trk(i) for i in range(12)]
random.seed(4); random.shuffle(TOP)
STATE = {"desc": "Mina bästa 2026", "snap": 1}
PL = {"pl": [trk(50)], "top": TOP}
PLAYLISTS = lambda: [{"id": "pl", "name": "2026", "snapshot_id": "s1"}, {"id": "top", "name": "top xx 2026", "snapshot_id": f"t{STATE['snap']}"}]
TASTE = {f"spotify:track:t{i}": i for i in range(20)}   # lägre nummer = bättre
PLAYS = []; SEEKS = []; DEVICES = [{"id": "pc", "name": "Dator", "type": "Computer", "is_active": True, "is_restricted": False}]

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1440, "height": 900})
        pg = await ctx.new_page()
        pg.on("pageerror", lambda e: print("PAGEERR", e))
        async def route(r):
            u, m = r.request.url, r.request.method
            body = None
            if "/me/playlists" in u: body = {"items": [{**x, "owner": {"id": "me"}, "items": {"total": len(PL[x["id"]])}} for x in PLAYLISTS()], "next": None}
            elif "/playlists/top/items" in u and m == "PUT":
                d = json.loads(r.request.post_data); L = PL["top"]; s, ib = d["range_start"], d["insert_before"]
                x = L[s]; L2 = L[:s] + L[s+1:]; L2.insert(ib if ib <= s else ib - 1, x); PL["top"] = L2; STATE["snap"] += 1
                body = {"snapshot_id": f"t{STATE['snap']}"}
            elif "/items" in u and "/playlists/" in u:
                its = PL[u.split("/playlists/")[1].split("/")[0]]; body = {"items": its, "next": None, "total": len(its)}
            elif "/playlists/top" in u and m == "PUT": STATE["desc"] = json.loads(r.request.post_data)["description"]; STATE["snap"] += 1; return await r.fulfill(status=200, body="")
            elif "/playlists/top" in u: body = {"snapshot_id": f"t{STATE['snap']}", "description": STATE["desc"].replace("&", "&amp;"), "name": "top xx 2026"}
            elif "/me/player/seek" in u: SEEKS.append(u.split("?")[1]); return await r.fulfill(status=204)
            elif "/me/player/play" in u: PLAYS.append(json.loads(r.request.post_data or "{}")); return await r.fulfill(status=204)
            elif "/me/player/devices" in u: body = {"devices": DEVICES}
            elif "/me/player" in u and m == "GET": return await r.fulfill(status=204)
            elif u.endswith("/v1/me"): body = {"id": "me"}
            else: return await r.fulfill(status=204)
            await r.fulfill(status=200, content_type="application/json", body=json.dumps(body))
        await pg.route("https://api.spotify.com/**", route)
        await pg.route("https://ws.audioscrobbler.com/**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{}'))
        await pg.goto(f"file://{OUT}/index.html")
        await pg.evaluate("localStorage.setItem('access_token','x');localStorage.setItem('scope','playlist-modify-private playlist-modify-public');localStorage.setItem('expires_at',String(Date.now()+1e7));localStorage.setItem('my_device','pc')")
        await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.screenshot(path=f"{OUT}/1-start.png")
        await pg.evaluate("openRank()"); await pg.wait_for_timeout(800)
        await pg.screenshot(path=f"{OUT}/2-oversikt.png")
        await pg.locator(".rkgo").click(); await pg.wait_for_timeout(400)
        # lyssna: tryck omslag A, sen B, snabbt -> bara ett play-anrop
        PLAYS.clear(); covs = pg.locator('.rkcov'); await covs.nth(0).click(); await covs.nth(1).click(); await pg.wait_for_timeout(1600)
        print("play-anrop efter två snabba tryck:", len(PLAYS), PLAYS[-1] if PLAYS else None, "| spola:", SEEKS)
        await pg.screenshot(path=f"{OUT}/3-duell.png")
        duels = 0; did_undo = did_out = False
        while await pg.evaluate("route.view") == 'duel' and duels < 200:
            ch, op = await pg.evaluate("[rkChal().uri, rk.items[rkMid()].t.uri]")
            if duels == 2 and not did_out:                      # en låt blir "inte aktuell"
                await pg.keyboard.press("ArrowDown"); did_out = ch.split(":")[-1]; await pg.wait_for_timeout(250)
                while await pg.evaluate("rk && rk.busy"): await pg.wait_for_timeout(50)
                continue
            if duels == 5 and not did_undo:                     # välj fel, ångra
                await pg.keyboard.press("ArrowRight" if TASTE[ch] < TASTE[op] else "ArrowLeft"); await pg.wait_for_timeout(250)
                await pg.keyboard.press("Backspace"); await pg.wait_for_timeout(300); did_undo = True; continue
            await pg.keyboard.press("ArrowLeft" if TASTE[ch] < TASTE[op] else "ArrowRight"); duels += 1
            await pg.wait_for_timeout(120)
            while await pg.evaluate("rk && rk.busy"): await pg.wait_for_timeout(50)
        order = [x["item"]["uri"].split(":")[-1] for x in PL["top"]]
        print("dueller:", duels, "| ordning i Spotify:", order)
        want = sorted([o for o in order if o != did_out], key=lambda o: int(o[1:])) + [did_out]
        print("rätt ordning:", order == want, "| utrensad:", did_out, "| beskrivning:", STATE["desc"])
        await pg.screenshot(path=f"{OUT}/4-klar.png")
        # ny låt läggs till i Spotify + omstart på "annan enhet" (rensa lokalt läge)
        PL["top"].append(trk(13)); TASTE["spotify:track:t13"] = 3.5; STATE["snap"] += 1
        await pg.evaluate("localStorage.removeItem('rank_state_v1')")
        await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.evaluate("openRank()"); await pg.wait_for_timeout(800)
        print("efter omstart:", await pg.evaluate("[rk.N, rk.M, rkU()]"))
        await pg.screenshot(path=f"{OUT}/5-ny-lat.png")
        await pg.locator(".rkgo").click(); await pg.wait_for_timeout(300)
        n = 0
        while await pg.evaluate("route.view") == 'duel' and n < 20:
            ch, op = await pg.evaluate("[rkChal().uri, rk.items[rkMid()].t.uri]")
            await pg.keyboard.press("ArrowLeft" if TASTE[ch] < TASTE[op] else "ArrowRight"); n += 1
            await pg.wait_for_timeout(120)
            while await pg.evaluate("rk && rk.busy"): await pg.wait_for_timeout(50)
        order = [x["item"]["uri"].split(":")[-1] for x in PL["top"]]
        print("ny låt, dueller:", n, "| plats för t13:", order.index("t13") + 1, "| ordning:", order)
        # ta tillbaka den utrensade
        await pg.get_by_text("Ta tillbaka").click(); await pg.wait_for_timeout(500)
        print("ta tillbaka:", await pg.evaluate("[rk.N, rk.M, rkU(), rkChal().uri]"), STATE["desc"])
        # synk med riktiga spelaren: Spotify spelar utmanaren 1:30 in -> kortet visar det; paus i minispelaren -> kortet pausar
        await pg.locator(".rkgo").click(); await pg.wait_for_timeout(1700)
        await pg.evaluate("updatePlayer({is_playing: true, progress_ms: 90000, item: rkChal(), device: {name: 'Dator'}})"); await pg.wait_for_timeout(700)
        print("synk spelar:", await pg.evaluate("[document.querySelector('.rkcard.on')?.dataset.uri === rkChal().uri, document.querySelector('.rkcard.on .tm')?.textContent]"))
        await pg.locator("#pPlay").click(); await pg.wait_for_timeout(700)
        print("synk paus:", await pg.evaluate("[!!document.querySelector('.rkcard.on'), document.querySelector('.rkcard .tm')?.textContent]"))
        await pg.screenshot(path=f"{OUT}/6-synk.png")
        await pg.evaluate("navigate({view:'rank'})"); await pg.wait_for_timeout(300)
        # Ändra: placera om plats 3 och sätt plats 5 som ute, rangordna klart igen
        await pg.get_by_role("button", name="Ändra").click(); await pg.wait_for_timeout(200)
        await pg.screenshot(path=f"{OUT}/7-andra.png")
        before = [x["item"]["uri"].split(":")[-1] for x in PL["top"]]
        await pg.get_by_role("button", name="Placera om").nth(2).click(); await pg.wait_for_timeout(500)
        await pg.get_by_role("button", name="Ute").nth(4).click(); await pg.wait_for_timeout(500)
        print("efter ändra:", await pg.evaluate("[rk.N, rk.M, rkU()]"), [x["item"]["uri"].split(":")[-1] for x in PL["top"]], STATE["desc"])
        await pg.evaluate("navigate({view:'duel'})"); await pg.wait_for_timeout(300)
        n = 0
        while await pg.evaluate("route.view") == 'duel' and n < 30:
            ch, op = await pg.evaluate("[rkChal().uri, rk.items[rkMid()].t.uri]")
            await pg.keyboard.press("ArrowLeft" if TASTE[ch] < TASTE[op] else "ArrowRight"); n += 1
            await pg.wait_for_timeout(120)
            while await pg.evaluate("rk && rk.busy"): await pg.wait_for_timeout(50)
        after = [x["item"]["uri"].split(":")[-1] for x in PL["top"]]
        print("omplacerat, dueller:", n, "|", after)
        await b.close()
    PL["top"].append(trk(14)); STATE["snap"] += 1          # en ny låt så att mobilen har något att duellera med
    async with async_playwright() as p:                     # mobil: skärmdump av duellen
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        pg = await ctx.new_page(); pg.on("pageerror", lambda e: print("PAGEERR", e))
        await pg.route("https://api.spotify.com/**", route)
        await pg.route("https://ws.audioscrobbler.com/**", lambda r: r.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{}'))
        await pg.goto(f"file://{OUT}/index.html")
        await pg.evaluate("localStorage.setItem('access_token','x');localStorage.setItem('scope','playlist-modify-private');localStorage.setItem('expires_at',String(Date.now()+1e7))")
        await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.screenshot(path=f"{OUT}/m1-bibliotek.png")
        await pg.evaluate("openRank()"); await pg.wait_for_timeout(800)
        await pg.screenshot(path=f"{OUT}/m2-oversikt.png", full_page=True)
        await pg.evaluate("navigate({view:'duel'})"); await pg.wait_for_timeout(400)
        await pg.screenshot(path=f"{OUT}/m3-duell.png")
        before = await pg.evaluate("[rk.lo, rk.hi]")
        box = await pg.locator('.rkduel').bounding_box(); y = box['y'] + 60
        await pg.touchscreen.tap(box['x'] + 300, y)  # bara för att väcka touch
        await pg.evaluate("""(() => { const d = document.querySelector('.rkduel'); const mk = (t, x) => new TouchEvent(t, {bubbles: true, touches: t === 'touchend' ? [] : [new Touch({identifier: 1, target: d, clientX: x, clientY: 300})], changedTouches: [new Touch({identifier: 1, target: d, clientX: x, clientY: 300})]});
          d.dispatchEvent(mk('touchstart', 300)); d.dispatchEvent(mk('touchmove', 150)); d.dispatchEvent(mk('touchend', 150)); })()""")
        await pg.wait_for_timeout(600)
        print("svep vänster:", before, "->", await pg.evaluate("[rk.lo, rk.hi, route.view]"))
        await b.close()

asyncio.run(run())
print("Skärmdumpar i", OUT)
