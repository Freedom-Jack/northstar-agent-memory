"""Independent Edge reader exercise, using only the browser controls."""
import hashlib
from playwright.sync_api import sync_playwright


def check(url, screens, report, query, goal):
    screens.mkdir(parents=True)
    with sync_playwright() as runtime, runtime.chromium.launch(channel="msedge", headless=True) as browser:
        report["edge"] = browser.version
        for width in (1280,360):
            current = {"errors": [], "screens": {}}
            report[str(width)] = current
            page = browser.new_page(viewport={"width":width,"height":960})
            page.on("pageerror",lambda error:current["errors"].append(type(error).__name__))
            page.set_default_timeout(18000)
            try:
                exercise(page, url, screens, width, current, query, goal)
            finally:
                page.close()


def exercise(page,url,screens,width,current,query,goal):
    def button(label):
        return page.get_by_role("button",name=label,exact=True)

    def shot(name):
        width_ok = page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        if dialog.is_visible():
            width_ok &= dialog.evaluate("node=>node.scrollWidth<=node.clientWidth")
        path = screens/f"{name}-{width}.png"
        page.screenshot(path=path,full_page=not dialog.is_visible())
        current["screens"][path.name] = {"fits":width_ok,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}

    query_box = page.locator("#query")
    results = page.locator("#result")
    dialog = page.get_by_role("dialog")
    draft = "我记得讨论前先把意见收齐了。"
    current["draft_stayed_local"] = True
    def inspect(request):
        if draft in (request.post_data or ""):
            current["draft_stayed_local"] = False
    page.on("request",inspect)
    page.goto(url)
    button("对照经历").wait_for()
    query_box.fill(query)
    if width==1280:
        button("先自己想想").click()
        page.get_by_label("临时回想草稿").fill(draft)
        current["before_recall_empty"] = not results.locator(".entry").count()
        shot("recall")
        button("展开原话与依据").click()
        results.get_by_text("对照刚才的回想",exact=True).click()
        results.get_by_text(draft,exact=True).wait_for()
    else:
        button("对照经历").click()
    results.locator(".entry").first.wait_for()
    current["comparison"] = results.inner_text()[:1600]
    shot("evidence")
    current["opened"] = []
    entries = results.locator(".entry")
    for index in range(min(2,entries.count())):
        entries.nth(index).get_by_role("button",name="查看依据",exact=True).click()
        dialog.wait_for()
        current["opened"].append(dialog.inner_text()[:600])
        if index==0:
            shot("source")
        button("关闭").click()
        dialog.wait_for(state="hidden")
    if button("质疑这组对照").count():
        button("质疑这组对照").click()
        current["dispute_left_quotes"] = entries.count()==2 and not page.locator(".application").count()
    if button("找相关经历").count():
        button("找相关经历").first.click()
        results.locator(".entry").first.wait_for()
        current["reverse"] = results.inner_text()[:1200]
        if button("跳过").count():
            button("跳过").click()
            results.locator(".pair").wait_for(state="hidden")
            current["skip"] = True

    def review():
        query_box.fill(goal)
        button("查找").click()
        entry = results.locator(".entry").filter(has_text=goal).first
        entry.get_by_role("button",name="查看依据",exact=True).click()
        button("这段对话还有哪些空白？").click()
        dialog.get_by_text("本次会话",exact=True).wait_for()
        if button("给我一项练习建议").count():
            button("给我一项练习建议").click()
            button("好，开始吧").wait_for()
        return dialog.locator(".interpretation")

    review_panel = review()
    current["review"] = review_panel.inner_text()[:1200]
    shot("review")
    show = review_panel.get_by_text("查看进度依据",exact=True)
    if show.count():
        show.first.click()
        button("本人发言").first.click()
        current["source"] = review_panel.locator(".evidence p").first.inner_text()
        show.first.click()
    if button("好，开始吧").count():
        go = width==360
        button("好，开始吧" if go else "先不要").click()
        review_panel.locator(".next p").wait_for()
        current["reply"] = review_panel.locator(".next").inner_text()
        current["agreed"] = go
        shot("accepted" if go else "rejected")
    button("关闭").click()
    page.reload()
    button("对照经历").wait_for()
    current["reopened"] = review().inner_text()[:1200]
    current["goal_remains"] = goal in current["reopened"]
