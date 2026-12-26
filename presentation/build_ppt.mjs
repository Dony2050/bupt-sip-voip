// 用已有的宽屏 PPTX 更新答辩稿。兼容增加时间轴前的 21 页底稿。只写新目录，绝不原地改动已有课件。
// node presentation/build_ppt.mjs <全新的输出目录> [作为底稿的 PPTX] [--draft]
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
import { slides, chartSource } from './slides.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const [out, source] = process.argv.slice(2).filter(t=>t !== '--draft');
if (!out) throw Error('请指定空的新目录。详细环境要求见 docs/交付与复现.md。');
const workspaceDir = path.resolve(out);
const input = source ? path.resolve(source) : path.join(here,'BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx');
const { SKILL_DIR, RUNTIME_PYTHON } = process.env;
const draftOnly = process.argv.includes('--draft');
// The final import check runs in a separate Node process. Resolve the
// authoring libraries and validator from the same module directory.
if (!SKILL_DIR || (!draftOnly && !RUNTIME_PYTHON)) throw Error('请配置 SKILL_DIR 和 RUNTIME_PYTHON。');
const modules = process.env.RUNTIME_NODE_MODULES || process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
if ((!draftOnly || modules) && (!modules || !path.isAbsolute(modules) ||
    !(await fs.stat(modules).catch(() => null))?.isDirectory())) {
  throw Error('请将 RUNTIME_NODE_MODULES 设为制作环境 node_modules 的绝对路径。详见 docs/交付与复现.md。');
}
const require = createRequire(modules ? path.join(modules, '__runtime__.cjs') : import.meta.url);
const { FileBlob, PresentationFile, SpreadsheetFile, Workbook } = await import(pathToFileURL(require.resolve('@oai/artifact-tool')).href);
const helperPath = file => path.join(SKILL_DIR, 'container_tools', file);
const helper = file => import(pathToFileURL(helperPath(file)).href);
const { defineLayoutSlot, fillLayoutSlot, addSlideNumber } = await helper('native_layout_slots.mjs');
const { finalizePresentation, makeSpeakerNotesParagraphs, applyPresentationChartFont } = await helper('artifact_tool_utils.mjs');
const staging = path.join(workspaceDir, 'staging');
const candidatePath = path.join(staging, 'candidate.pptx');
const name = 'BUPT_计网实验_基于PJSIP的音视频SIP通信系统汇报.pptx';
const finalPath = path.join(workspaceDir,'final',name);
const family = 'PingFang SC';
const fontPolicy = {basis:'design',families:[family]};
const navy='#132B4D',ink='#162D47',blue='#143D72',accent='#005C82',slate='#405974',white='#FFFFFF',pale='#BDD9FA';
const box = (left,top,width,height) => ({left,top,width,height});
const style = (size,color=ink,bold=false,more={}) => ({
  fontSize:size+'pt',typeface:family,color,bold,insets:0,wrap:'square',autoFit:'none',
  alignment:'left',verticalAlignment:'top',...more,
});
await fs.mkdir(path.dirname(workspaceDir),{recursive:true});
await fs.mkdir(workspaceDir);
await fs.mkdir(staging);
await fs.mkdir(path.dirname(finalPath));
const presentation = await PresentationFile.importPptx(await FileBlob.load(input));
const before = await presentation.inspect({select:'$.slides[*]',include:['id','index','layout','elements.id','elements.name','elements.text','notes.text']});
await fs.writeFile(path.join(staging,'before.ndjson'),before.ndjson);
if (presentation.slides.items.length===21 && slides.length===22) {
  const {index}=presentation.slides.insert({after:presentation.slides.items[18]});
  assert.equal(index,19);
}
assert.equal(presentation.slides.items.length,slides.length);
const {width,height}=presentation.slides.items[0].frame;
assert.equal(Math.round(width*9525),12191695);
assert.equal(Math.round(height*9525),6858000);
// 旧稿所有页面均使用 Blank，页码、标题与截图逐页绘制，旧样本不能沿用。
// 复用原页面及其顺序。第一次迁移到公共版式，此后直接复用已生成的占位符。
const previous = (await presentation.inspect({select:'$.slides[*].elements[*]',include:['id']})).records;
presentation.delete(previous);
presentation.theme.defaultFont = family;
const masters = new Map(), layouts = new Map();
function master(mode) {
  if (masters.has(mode)) return masters.get(mode);
  const name='BUPT '+mode;
  let m=presentation.masters.items.find(m=>m.name===name);
  if (!m) {
    m=presentation.masters.add(name);
    if (mode!=='cover') addSlideNumber(m,{
      position:box(1159,668,65,30),style:style(11,mode==='close'?pale:slate,false,{alignment:'right'})});
  }
  masters.set(mode,m);
  return m;
}
function layout(type,mode) {
  const key='BUPT '+type;
  if (layouts.has(key)) return layouts.get(key);
  const existing=presentation.layouts.items.find(x=>x.name===key);
  const base=existing ?? presentation.layouts.add(key);
  if (!existing) base.setParentLayoutId(master(mode).id);
  const info={base,slots:new Map(),existing:Boolean(existing)};
  layouts.set(key,info);
  return info;
}
function pageLayout(page) {
  if (page.cover) return layout('cover page','cover');
  if (page.closing) return layout('field check','close');
  if (page.architecture) return layout('protocol paths','body');
  if (page.chart) return layout('audio evidence','body');
  if (page.table) return layout(page.summary?'comparison':'index','body');
  if (page.captions) return layout('paired screenshots','body');
  return layout('desktop and notes','body');
}
function write(slide,info,index,type,name,position,style,text) {
  let slot=info.slots.get(index);
  if (!slot) {
    slot=info.existing ? info.base.placeholders.getAll().find(s=>s.placeholderIndex===index)
      : defineLayoutSlot(info.base,{name,type,index,position,style});
    if (!slot) throw Error('底稿缺少对应版式字段 '+name);
    info.slots.set(index,slot);
  }
  if (text) fillLayoutSlot(slide,slot,text);
}
async function picture(slide,photo,area) {
  const blob=await fs.readFile(photo.path);
  const iw=blob.readUInt32BE(16), ih=blob.readUInt32BE(20);
  const k=Math.min(area.width/iw,area.height/ih);
  const position=box(area.left+(area.width-k*iw)/2,area.top+(area.height-k*ih)/2,k*iw,k*ih);
  slide.images.add({blob,contentType:'image/png',fit:'contain',alt:photo.alt,position});
}
function architecture(slide) {
  const darkGreen='#08665F';
  function node(name, text, frame, fill, color=white, size=18) {
    const shape=slide.shapes.add({
      name,geometry:'rect',position:frame,fill,line:{style:'solid',width:0,fill:'none'},
    });
    shape.text=text;
    shape.text.style=style(size,color,true,{alignment:'center',verticalAlignment:'middle'});
    return shape;
  }
  function link(a,b,vertical,color) {
    const end={type:'triangle',width:'med',length:'med'};
    slide.shapes.connect(a,b,{kind:'straight',fromSide:vertical?'bottom':'right',toSide:vertical?'top':'left',
      head:end,tail:end,line:{style:'solid',width:2.5,fill:color}});
  }
  function explain(name,text,x,y,w,h,color=slate,bold=false) {
    const label=slide.shapes.add({name,geometry:'textbox',position:box(x,y,w,h),fill:'none',line:{width:0,fill:'none'}});
    label.text=text;
    label.text.style=style(17,color,bold,{alignment:'center',verticalAlignment:'middle'});
  }
  const [a,b]=[56,935].map((x,i)=>{
    const who=i===0?'3001':'3002';
    const ui=node(who+' window',who+' 的 Qt 界面',box(x,175,289,68),'#E3EEF9',blue);
    const sip=node(who+' signaling','SipEngine\nPJSUA',box(x,325,289,90),blue);
    const media=node(who+' media','PJMEDIA\n音视频编解码',box(x,508,289,92),darkGreen);
    link(ui,sip,true,slate);link(sip,media,true,slate);
    return {sip,media};
  });
  explain('Callback boundary','界面发出通话命令。工作线程复制事件，\n由 Qt 主线程核对通话编号后更新窗口。',361,171,558,86);
  const proxy=node('SIP proxy','Python 呼叫中心\n注册与代理',box(493,325,294,90),blue);
  link(a.sip,proxy,false,blue);
  link(proxy,b.sip,false,blue);
  explain('SIP A','SIP',350,314,138,45,blue,true);
  explain('SIP B','SIP',792,314,138,45,blue,true);
  link(a.media,b.media,false,darkGreen);
  explain('Media protocol','RTP 传递媒体，RTCP 反馈接收质量',357,492,566,53,darkGreen,true);
  explain('Selected SDP','Speex 语音与 H.264 视频使用独立的端口',359,568,562,52);
}

function addTable(slide,model,summary) {
  const {rows:values,widths,right=[]}=model;
  const n=values.length, m=widths.length;
  assert.equal(widths.reduce((a,b)=>a+b),1168);
  assert.ok(values.every(v=>v.length===m));
  const header=62;
  const total=summary?348:458;
  const table=slide.tables.add({rows:n,columns:m,left:56,top:166,width:1168,height:total,columnWidths:widths,values});
  table.styleOptions={headerRow:false,bandedRows:false,bandedColumns:false,firstColumn:false,lastColumn:false,totalRow:false};
  for (let i=0;i<n;i++) {
    table.rows[i].height=i===0?header:(total-header)/(n-1);
    for (let j=0;j<m;j++) {
      const cell=table.getCell(i,j);
      cell.fill=(!i?blue:(i%2?'#F0F5FA':'#FBFCFE'));
      cell.anchor='center';
      cell.margins={left:15,right:15,top:4,bottom:4};
      cell.text.style={typeface:family,fontSize:'17pt',bold:i===0||j===0,
        alignment:right.includes(j)?'right':'left',verticalAlignment:'middle',
        color:i===0?white:(j===0?blue:ink)};
    }
  }
  table.borders.assign({style:'solid',width:1,fill:'#D6E2EE'});
}
function addChart(slide,series) {
  const txt={typeface:family,fontSize:'15pt',fill:ink};
  const chart=slide.charts.add('bar',{
    position:box(56,221,680,401),categories:['双方通话','3001 静音'],
    series:series.map((s,i)=>({...s,valuesFormatCode:'0.00',fill:[blue,'#047E79'][i]})),
    hasLegend:true,legend:{position:'bottom',overlay:false,textStyle:txt},
    barOptions:{direction:'column',grouping:'clustered',overlap:0,gapWidth:78},
    xAxis:{textStyle:txt,majorGridlines:null},
    yAxis:{min:0,max:6400,majorUnit:2000,numberFormatCode:'0',textStyle:txt,majorGridlines:{style:'solid',fill:'#CFDDEA',width:1}},
    dataLabels:{showValue:true,position:'outEnd',numberFormatCode:'0.00',numberFormatSourceLinked:false,textStyle:{...txt,bold:true}},
    chartFill:white,chartLine:{style:'solid',fill:'none',width:0},
  });
  applyPresentationChartFont(chart,{fontFamily:family});
}

// 导出器建好图表和系列引用后，用同一套数据生成嵌入工作簿。保留导出器确定的
// 工作表名、两个分类区和数值区。仅替换独立的 XLSX 资源，不修改幻灯片或图表 XML。
async function attachData(m, sourcePath, targetPath) {
  const JSZip = require('jszip');
  const zip = await JSZip.loadAsync(await fs.readFile(sourcePath));
  const books = zip.file(/\/charts\/embeddings\/[^/]+\.xlsx$/);
  assert.equal(books.length,1);
  const workbook = Workbook.create({defaultFont:family});
  const ws = workbook.worksheets.add('Chart Data');
  ws.getRange('A1:D3').values=[
    ['工况（PCM 采样值）',m[0].name,'工况（PCM 采样值）',m[1].name],
    ...['双方通话','3001 静音'].map((s,i)=>[s,m[0].values[i],s,m[1].values[i]]),
  ];
  ws.getRange('A1:D5').format.font={name:family,size:12,color:ink};
  ws.getRange('A1:D5').format.columnWidth=25;
  ws.getRange('A1:D3').format.rowHeight=24;
  ws.getRange('A1:D1').format.fill=blue;
  ws.getRange('A1:D1').format.font={name:family,size:12,bold:true,color:white};
  for (const column of ['B','D']) ws.getRange(column+'2:'+column+'3').setNumberFormat('0.00');
  ws.getRange('A5:D5').merge();
  ws.getRange('A5').values=[['Source  '+chartSource]];
  ws.getRange('A5:D5').format.wrapText=true;
  ws.getRange('A5:D5').format.rowHeight=80;
  const dataFile=path.join(staging,'audio-evidence.xlsx');
  await (await SpreadsheetFile.exportXlsx(workbook)).save(dataFile);
  zip.file(books[0].name,await fs.readFile(dataFile));
  await fs.writeFile(targetPath,await zip.generateAsync({type:'nodebuffer',compression:'DEFLATE'}));
}

async function compose(slide,page) {
  const info=pageLayout(page);
  const headings=[page.title,page.subtitle,...(page.points??page.captions??[]).map(([h])=>h)];
  for (const h of headings) assert.ok(!/[。.]$/.test(h),h);
  const put=(slot,type,label,area,format,text)=>write(slide,info,slot,type,label,area,format,text);
  slide.setLayout(info.base);
  slide.background.fill=page.closing||page.cover?navy:white;
  slide.speakerNotes.text=makeSpeakerNotesParagraphs({cues:page.cues,sources:page.sources});
  if (page.cover) {
    put(0,'title','Title',box(50,212,547,166),style(40,white,true),page.title);
    put(1,'body','Course',box(52,70,520,94),style(19,pale,true),page.subtitle);
    put(2,'body','Presenters',box(53,426,506,92),style(19,white,true),page.authors);
    put(3,'body','Instructor',box(53,539,460,46),style(17,white),page.teacher);
    put(4,'body','Date',box(53,601,450,48),style(16,pale,false,{italic:true}),page.date);
    await picture(slide,page.pictures[0],box(617,95,619,530));
    return;
  }
  const dark=page.closing;
  put(0,'title','Title',box(56,30,1010,66),style(32,dark?white:blue,true),page.title);
  put(1,'subtitle','Subtitle',box(56,103,1168,47),style(18,dark?pale:slate),page.subtitle);
  put(2,'body','Section',box(1074,45,150,34),style(14,dark?pale:accent,true,{alignment:'right'}),page.section);
  put(3,'body','Footnote',box(56,668,1088,32),style(11,dark?pale:slate),page.foot);
  if (page.architecture) {
    architecture(slide);
  } else if (page.table) {
    addTable(slide,page.table,page.summary);
    if (page.summary) put(4,'body','Interpretation',box(56,551,1168,98),style(19,blue,true),page.summary);
  } else if (page.captions) {
    for (const [i,[h,t]] of page.captions.entries()) {
      const x=56+i*600;
      await picture(slide,page.pictures[i],box(x,161,568,358));
      put(4+2*i,'body','Panel heading '+(i+1),box(x,538,568,37),style(18,blue,true),h);
      put(5+2*i,'body','Panel text '+(i+1),box(x,583,568,108),style(17),t);
    }
  } else if (dark) {
    for (const [i,[h,t]] of page.points.entries()) {
      const y=206+i*144;
      put(4+2*i,'body','Panel heading '+(i+1),box(56,y,320,57),style(23,pale,true),h);
      put(5+2*i,'body','Panel text '+(i+1),box(394,y+1,830,116),style(20,white),t);
    }
  } else {
    if (page.chart) {
      put(10,'body','Chart heading',box(56,171,682,47),style(18,blue,true),page.chartTitle);
      addChart(slide,page.chart);
    } else {
      await picture(slide,page.pictures[0],box(56,162,682,480));
    }
    for (const [i,[h,t]] of page.points.entries()) {
      const x=774, y=164+i*164;
      put(4+2*i,'body','Panel heading '+(i+1),box(x,y,450,39),style(19,blue,true),h);
      put(5+2*i,'body','Panel text '+(i+1),box(x,y+44,450,114),style(17),t);
    }
  }
}
for (const [i,page] of slides.entries()) await compose(presentation.slides.items[i],page);
const after=await presentation.inspect({select:'$.slides[*]',include:['id','index','layout','elements.id','elements.name','elements.text','notes.text']});
await fs.writeFile(path.join(staging,'after.ndjson'),after.ndjson);
const raw=path.join(staging,'slides-only.pptx');
await (await PresentationFile.exportPptx(presentation)).save(raw);
await attachData(slides.find(s=>s.chart).chart,raw,candidatePath);
console.log('草稿',candidatePath);
if (!draftOnly) {
  const requiredNativeTableOwnerSlides=slides.flatMap((s,i)=>s.table?[i+1]:[]);
  const requiredNativeChartOwnerSlides=slides.flatMap((s,i)=>s.chart?[i+1]:[]);
  await finalizePresentation({
    workspaceDir,candidatePath,finalPath,pythonExecutable:RUNTIME_PYTHON,fontPolicy,
    requiredNativeTableOwnerSlides,requiredNativeChartOwnerSlides,
    requiredEmbeddedWorkbookChartOwnerSlides:requiredNativeChartOwnerSlides,
    integrityValidatorPath:helperPath('inspect_presentation_package_integrity.py'),
    layoutValidatorPath:helperPath('inspect_presentation_layout_geometry.py'),
    layoutArgs:['--expected-slide-size-emu','12191695,6858000','--validate-bullet-geometry',
      ...requiredNativeTableOwnerSlides.flatMap(n=>['--require-native-table-slide',String(n)])],
    verifyArtifactToolImport:true,receiptPath:path.join(staging,'validation.json'),
  });
  console.log('课件',finalPath);
}
