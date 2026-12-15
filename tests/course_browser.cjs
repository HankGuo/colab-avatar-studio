'use strict';
// Requires Playwright, an H.264/AAC-capable Chromium, FFmpeg and ffprobe.
// Set VIDEO_STUDIO_PATH for an additional live handoff to the companion editor.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const studio = path.resolve(__dirname,'../scripts/studio.py');
const python = process.env.PYTHON || 'python3';
const cli = (...args) => execFileSync(python,args,{encoding:'utf8',timeout:90000});

async function run() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'local-course-'));
  let browser,editor;
  try {
    cli(path.join(__dirname,'course_fixture.py'),dir);
    const home = path.join(dir,'private'), manifest = path.join(dir,'course.json');
    const course = (...options) => JSON.parse(cli(studio,'--studio-dir',home,'course',manifest,...options));
    const plan = course();
    assert.equal(plan.would_contact_colab,false);
    const result = course('--approve',plan.review_digest);
    const verified = course('--verify');
    assert.equal(result.edition,verified.edition);
    browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
    const page = await browser.newPage({viewport:{width:1360,height:900},acceptDownloads:true});
    const errors = [], external = [];
    page.on('pageerror',(err) => errors.push(err.message));
    page.on('request',(req)=> { if (/^https?:/.test(req.url()) && !req.url().startsWith(editor?.url+'/')) external.push(req.url()); });
    page.on('dialog',(d) => d.accept());
    page.setDefaultTimeout(15000);
    await page.goto(pathToFileURL(path.join(result.root,'learner/index.html')).href);
    await page.waitForFunction(() => document.querySelector('video').readyState>=1);
    assert.equal(await page.locator('h1').textContent(),'Orientation · 入门');
    assert.equal(await page.locator('nav button').count(),2);
    assert.equal(await page.evaluate(() => document.querySelector('video').textTracks[0].cues.length),3);
    await page.locator('video').evaluate((v) => { v.pause(); v.currentTime=1.75; });
    await page.waitForFunction(() => !document.querySelector('video').seeking);
    await page.locator('#language').selectOption('1');
    // 50% through chapter 2 in zh should remain halfway through chapter 2
    // in en even though the first chapter is twice as long there.
    await page.waitForFunction(() => {
      const v = document.querySelector('video');
      return v.readyState>=1 && !v.seeking && Math.abs(v.currentTime-2.5)<0.1;
    });
    assert.equal(await page.locator('#chapter').textContent(),'Practice');
    await page.locator('#search').fill('first note');
    assert.equal(await page.locator('nav button').count(),1);
    await page.locator('nav button').click();
    await page.waitForFunction(() => document.querySelector('video').currentTime < 1 && !document.querySelector('video').paused);
    await page.evaluate(() => document.querySelector('video').pause());
    await page.locator('#language').selectOption('0');
    await page.waitForFunction(() => !document.querySelector('#language').disabled);
    if (process.env.COURSE_SCREENSHOT) await page.screenshot({path:process.env.COURSE_SCREENSHOT});
    await page.setViewportSize({width:370,height:760});
    await page.locator('#search').fill('节奏');
    await page.locator('nav button').click();
    await page.waitForFunction(() => document.querySelector('video').currentTime>=1.48);
    assert.equal(await page.locator('nav button').count(),1);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors,[]);
    assert.deepEqual(external,[]);
    console.log('PASS: CLI → verified course → offline file:// Chromium player; 2 languages, aligned chapter progress, caption search, mobile, zero HTTP');
    if (process.env.VIDEO_STUDIO_PATH) {
      const { createStudio } = require(path.resolve(process.env.VIDEO_STUDIO_PATH,'server.js'));
      process.env.VIDEO_STUDIO_USER_DATA = path.join(dir,'finish');
      editor = await createStudio({port:0,openBrowser:false});
      await page.setViewportSize({width:1400,height:950});
      await page.goto(editor.url);
      await page.locator('[data-cut=deliver]').click();
      const clip = (name) => path.join(result.root,'editor/en',name);
      await page.locator('#deliver-files').setInputFiles([clip('scene-02.mp4'),clip('scene-01.mp4')]);
      await page.locator('#deliver-strip button').nth(1).waitFor();
      await page.locator('#deliver-plan').setInputFiles(clip('finish.json'));
      await page.locator('#deliver-state').filter({hasText:'原片指纹一致'}).waitFor();
      assert.equal(await page.locator('#deliver-caption').inputValue(),'First note');
      assert.equal(await page.locator('#deliver-format').inputValue(),'landscape');
      await page.locator('#deliver-format').selectOption('portrait');
      await page.locator('#deliver-render').click();
      await page.locator('#deliver-cancel').waitFor({state:'hidden',timeout:60000});
      assert.match(await page.locator('#deliver-state').textContent(),/72 帧/);
      const [movie] = await Promise.all([page.waitForEvent('download'),page.locator('#deliver-download').click()]);
      const file = path.join(dir,'vertical.mp4');
      await movie.saveAs(file);
      const meta = JSON.parse(execFileSync('ffprobe',['-v','error','-of','json','-show_streams',file]));
      const v = meta.streams[0];
      assert.deepEqual([v.width,v.height,Number(v.nb_frames)],[720,1280,72]);
      execFileSync('ffmpeg',['-xerror','-loglevel','error','-i',file,'-f','null','-']);
      assert.equal(editor.tasks.list().length,0);
      assert.deepEqual(errors,[]);
      assert.deepEqual(external,[]);
      console.log('PASS: course → Video Studio (reverse selection) → SHA restore → 72-frame portrait MP4 → full decode; no generation jobs');
    }
  } finally {
    await browser?.close();
    if (editor) { editor.tasks.stop(); editor.server.closeAllConnections(); editor.server.close(); }
    fs.rmSync(dir,{recursive:true,force:true});
  }
}
run().catch((err)=>{console.error(err);process.exitCode=1;});
