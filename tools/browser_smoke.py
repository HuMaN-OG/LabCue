"""Optional browser smoke: pip install playwright; install Chromium first."""
import sys,tempfile,os,subprocess,time,socket
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env={**os.environ,'LABCUE_DATA_DIR':td,'LABCUE_CLOUD_CONSENT':'no'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('LABCUE_CHROMIUM') or None,headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            for _ in range(30):
                try:page.goto(f'http://127.0.0.1:{port}',timeout=2000);break
                except Exception:time.sleep(.3)
            page.get_by_role('button',name='Open a video').click();page.locator('#file').set_input_files(str(ROOT/'demo/source.mp4'));page.get_by_role('button',name='Analyze tutorial').click();page.locator('.cue').first.wait_for(timeout=60000)
            assert page.locator('.cue').count()==3
            page.locator('.cue').first.get_by_role('checkbox').check();page.get_by_role('button',name='Save review').click();page.wait_for_function("document.querySelector('#status').textContent==='Review saved.'")
            page.get_by_role('button',name='Generate described video').click();page.get_by_role('link',name='Described MP4').wait_for(timeout=60000)
            assert not errors,errors
            page.screenshot(path=str(ROOT/'docs/workspace.png'),full_page=True)
            page.reload();page.locator('#history option').nth(1).wait_for(state='attached');page.locator('#history').select_option(index=1);page.get_by_role('button',name='Open',exact=True).click();page.get_by_role('link',name='Described MP4').wait_for(timeout=10000)
            page.get_by_role('button',name='Original').focus();page.keyboard.press('Enter');assert page.get_by_role('button',name='Original').get_attribute('aria-pressed')=='true'
            assert not errors,errors;browser.close();print('Browser smoke passed: upload, review, export, reload/reopen, keyboard playback.')
    finally:server.terminate();server.wait(timeout=10)
