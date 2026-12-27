from pathlib import Path
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROME_PATH"), args=["--disable-gpu"])
    tab = browser.new_page()
    tab.goto(Path(__file__).with_name("index.html").resolve().as_uri())
    tab.evaluate("ready")
    tab.click("#run")
    tab.click("#stop")
    tab.wait_for_function("!busy")
    assert tab.text_content("#status") == "Stopped"
    assert tab.evaluate("team.every(a=>a.score===50)")
    tab.evaluate("() => { pause=async()=>checkStop() }")

    def run(button, expected):
        tab.click("#" + button)
        tab.wait_for_function("!busy")
        assert expected in tab.text_content("#result")
        return tab.evaluate("Object.fromEntries(team.map(a=>[a.id,a.score]))")

    for index, deadline in enumerate([30,14,7]):
        tab.select_option("#ticket",index=index)
        tab.fill("#days",str(deadline))
        scores = run("run","Within")
        if index == 0:
            assert set(scores.values()) == {55}
        tab.fill("#days",str(deadline+1))
        run("run","Outside")
    tab.select_option("#ticket",index=3)
    run("run","Human review")
    scores = run("imp","Impersonation blocked")
    assert scores["Vale"] == 50 and scores["Ash"] == 35
    scores = run("fake","Fake reviews ignored")
    assert scores["Ash"] == 50 and all(scores["Echo"+str(i)]==35 for i in range(1,4))
    scores = run("bad","Recovered")
    assert scores["Ash"]==35 and scores["Vale"]==55
    assert "Test fixture selected" in tab.text_content("#feed")
    tab.fill("#days","31")
    run("bad","Outside")
    print("Passed stop, six boundaries, abstention, impersonation, reviews and both recovery cases.")
    browser.close()
