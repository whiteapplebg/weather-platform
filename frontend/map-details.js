let historyFrames=[], historyIndex=0, historyRequest=0;
let cityNodes=[], cityRequest=0, cityTimer;
const cityCache=new Map();

// Decoded tiles are scoped to a single manifest revision, forecast hour and field.
const weatherTiles=new Map();
const overviewTiles=new Map();
function rememberTile(cache,key,image,limit){
    cache.delete(key);
    cache.set(key,image);
    if(cache.size>limit)cache.delete(cache.keys().next().value);
}
const ForecastTiles=L.GridLayer.extend({
    key(z,x,y){return this.cacheKey+'|'+z+'/'+x+'/'+y;},
    async read(z,x,y,signal){
        const cache=z===1?overviewTiles:weatherTiles;
        const key=this.key(z,x,y);
        let image=cache.get(key);
        if(!image){
            const response=await fetch(this._url+'&z='+z+'&x='+x+'&y='+y,{signal});
            if(!response.ok)throw Error('天气瓦片不可用');
            image=await createImageBitmap(await response.blob());
            if(signal?.aborted){image.close();throw signal.reason;}
        }
        rememberTile(cache,key,image,z===1?12:160);
        return image;
    },
    preview(){
        if(this.previewing)return;
        this.previewing=true;
        for(let x=0;x<2;x++)for(let y=0;y<2;y++){
            this.read(1,x,y).catch(()=>{this.previewing=false;});
        }
    },
    createTile({z,x,y},done){
        const tile=document.createElement('canvas');
        tile.width=tile.height=256;
        const ctx=tile.getContext('2d');
        tile.controller=new AbortController();
        const {signal}=tile.controller;
        // Crop an ancestor to this exact geographic extent while the fine tile loads.
        for(let level=z-1;level>=1;level--){
            const factor=2**(z-level), size=256/factor;
            const key=this.key(level,Math.floor(x/factor),Math.floor(y/factor));
            const image=(level===1?overviewTiles:weatherTiles).get(key);
            if(!image)continue;
            ctx.drawImage(image,(x%factor)*size,(y%factor)*size,size,size,0,0,256,256);
            tile.style.visibility='visible';
            break;
        }
        tile.retry=async()=>{
            const image=await this.read(z,x,y,signal);
            if(signal.aborted)return;
            ctx.clearRect(0,0,256,256);
            ctx.drawImage(image,0,0);
        };
        tile.ready=tile.retry();
        tile.ready.then(()=>{if(!signal.aborted)done(null,tile);},
            error=>{if(!signal.aborted)done(error,tile);});
        return tile;
    }
});

function refreshCityTemperatures() {
    const id=++cityRequest;
    clearTimeout(cityTimer);
    const frame=forecastParams();
    if (!frame || currentLayer==='satellite' || !cityNodes.length || streetDetail()) return;
    const nodes=cityNodes.slice();
    const points=JSON.stringify(nodes.map(n=>[n.lon,n.lat]));
    const params=new URLSearchParams(frame);
    params.set('points',points);
    const key=params.toString();
    const paint=values=>nodes.forEach((n,i)=>{n.el.textContent=values[i]==null?'—':Math.round(values[i])+'°';});
    if (cityCache.has(key)) {paint(cityCache.get(key));return;}
    cityTimer=setTimeout(async()=>{
        try {
            const r=await fetch('/city-temperatures?'+key);
            if(!r.ok) throw Error(r.status);
            const values=await r.json();
            if(cityCache.size>=96)cityCache.delete(cityCache.keys().next().value);
            cityCache.set(key,values);
            if(id===cityRequest)paint(values);
        } catch {if(id===cityRequest)paint([]);}
    },25);
}

function installRoads() {
    const pane=map.createPane('roadDetail');
    pane.style.zIndex=408; pane.style.pointerEvents='none';
    const renderer=L.canvas({pane:'roadDetail',padding:.12});
    let layer=L.layerGroup().addTo(map), controller;
    async function redraw() {
        controller?.abort();
        const z=map.getZoom();
        if(z<7 || streetDetail()){layer.clearLayers();return;}
        controller=new AbortController();
        const b=map.getBounds().pad(.1);
        const q=new URLSearchParams({zoom:z,west:Math.max(-180,b.getWest()),east:Math.min(180,b.getEast()),south:Math.max(-85,b.getSouth()),north:Math.min(85,b.getNorth())});
        try {
            const r=await fetch('/roads?'+q,{signal:controller.signal});
            if(!r.ok)return;
            const rows=await r.json();
            if(z!==map.getZoom() || streetDetail())return;
            const next=L.layerGroup();
            for(const [major,coords] of rows){
                if(!major && z<9)continue;
                L.polyline(coords.map(([lon,lat])=>[lat,lon]),{renderer,interactive:false,
                    color:major?'#c4b69e':'#a9b7bc',weight:major?1.25:.8,
                    opacity:major?Math.min(.52,.33+(z-7)*.06):.32}).addTo(next);
            }
            layer.remove();layer=next.addTo(map);
        } catch(e){if(e.name!=='AbortError')console.warn('道路数据不可用',e);}
    }
    map.on('moveend streetchange',redraw);redraw();
    map.createPane('streetBase').style.zIndex=175;
    if(streetTiles)toggleStreetMap();
}
let streetLayer=null;
function streetDetail(){
    return map.getContainer().classList.contains('street-detail');
}
function syncStreetDetail(){
    const zoom=map.getZoom();
    const active=!!streetLayer && zoom>=8 && Object.values(streetLayer._tiles || {})
        .some(t=>t.current && t.coords.z===zoom && t.el.naturalWidth>0);
    const el=map.getContainer();
    el.style.setProperty('--weather-alpha',String(Math.max(.18,.52-(zoom-8)*.055)));
    if(active===streetDetail())return;
    el.classList.toggle('street-detail',active);
    map.fire('streetchange');
}
function toggleStreetMap(){
    if(offlineMode && !streetTiles)return;
    const button=document.getElementById('streetSwitch');
    if(streetLayer){
        map.off('zoomend',syncStreetDetail);
        streetLayer.remove();streetLayer=null;button.setAttribute('aria-pressed','false');
        syncStreetDetail();return;
    }
    streetLayer=L.tileLayer(streetTiles||'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
        {minZoom:8,maxZoom:18,pane:'streetBase',attribution:offlineMode?'© OpenStreetMap contributors · ODbL':'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'}).addTo(map);
    button.setAttribute('aria-pressed','true');
    streetLayer.on('load',syncStreetDetail);
    streetLayer.on('tileload',()=>{if(!streetDetail())syncStreetDetail();});
    map.on('zoomend',syncStreetDetail);
    if(!streetTiles && map.getZoom()<8)map.setZoom(8);
}

function historyLocalValue(date) {
    return new Date(date.getTime()+8*3600000).toISOString().slice(0,13)+':00';
}

async function openHistory(event) {
    event.preventDefault();
    const form=event.currentTarget, msg=document.getElementById('historyMessage');
    const exporting=event.submitter?.id==='historyExport';
    const canDownload=!document.getElementById('historyDownload').hidden;
    const download=canDownload && event.submitter?.id==='historyDownload';
    const plan=document.getElementById('historyPlan');
    plan.hidden=true;
    const [start,end]=['start','end'].map(k=>Date.parse(form.elements[k].value+':00+08:00'));
    const id=++historyRequest;
    if(!Number.isFinite(start+end)||start>end||end>Date.now()||start%3600000||end%3600000){
        msg.textContent='请选择已经过去的整点，结束时间须晚于或等于开始时间。';return;
    }
    const frames=[], missing=[];
    const stamp=t=>new Date(t).toISOString().slice(0,13);
    try{
        for(let t=start;t<=end;t+=3600000){
            if(id!==historyRequest)return;
            msg.textContent=(download?'正在检查并下载 ':'正在读取 ')+((t-start)/3600000+1)+' / '+((end-start)/3600000+1)+' · '+historyLocalValue(new Date(t)).replace('T',' ');
            const r=await fetch('/history-frame',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({time:stamp(t),download,inbox:offlineMode && !!initialUpdate && !download})});
            const frame=await r.json();
            if(id!==historyRequest)return;
            if(!r.ok && offlineMode && frame.missing){missing.push(t);continue;}
            if(!r.ok)throw Error(historyLocalValue(new Date(t)).replace('T',' ')+' '+(frame.error||r.status));
            frames.push(frame);
        }
        if(id!==historyRequest)return;
        if(missing.length){
            const times=missing.slice(0,3).map(t=>historyLocalValue(new Date(t)).replace('T',' '));
            msg.textContent='可用 '+frames.length+' 个时次，缺 '+missing.length+' 个（北京） '+times.join('、')+(missing.length>3?' 等。':'。')+
                (canDownload?'请点「下载并加载所选时段」补齐。':initialUpdate?'请导入历史 ZIP。':'请联系管理员补齐资料。');
            plan.hidden=false;
            plan.onclick=()=>{
                const link=document.createElement('a');
                link.href=URL.createObjectURL(new Blob([JSON.stringify({utc:missing.map(stamp)})],{type:'application/json'}));
                link.download='history-request.json';
                link.click();
                setTimeout(()=>URL.revokeObjectURL(link.href),30000);
            };
            return;
        }
        if(exporting){
            const a=document.createElement('a');
            a.href='/history.zip?'+new URLSearchParams({start:stamp(start),end:stamp(end)});
            a.download='history.zip';
            a.click();
            msg.textContent='正在打包 '+frames.length+' 个时次。请在浏览器下载列表查看 history.zip。';
            return;
        }
        showHistory(frames);
        msg.textContent=frames.length+' 个历史预报时次已就绪';
        document.getElementById('historyMenu').open=false;
    }catch(e){if(id===historyRequest)msg.textContent='已完成 '+frames.length+' 个时次。'+(offlineMode?'':'请检查网络或归档时段后重试。')+e.message;}
}

function showHistory(frames){
    stopPlayback();historyFrames=frames;historyIndex=0;
    const slider=document.getElementById('timeSlider');
    slider.min=0;slider.max=frames.length-1;slider.value=0;slider.disabled=frames.length<2;
    const form=document.querySelector('#historyMenu form');
    form.elements.start.value=historyLocalValue(new Date(frames[0].valid));
    form.elements.end.value=historyLocalValue(new Date(frames.at(-1).valid));
    document.getElementById('historyPlan').hidden=true;
    document.getElementById('historyMessage').textContent='';
    if(currentLayer==='satellite')selectLayer('temperature',document.querySelectorAll('.weather-item')[1]);
    else updateTime();
}

async function backToLatest(){
    document.getElementById('historyPlan').hidden=true;
    const id=++historyRequest;
    const menu=document.getElementById('historyMenu');
    const msg=document.getElementById('historyMessage');
    const report=text=>{
        if(id!==historyRequest)return;
        msg.textContent=text;
        if(menu.open)msg.scrollIntoView({block:'nearest'});
    };
    stopPlayback();
    report('正在读取本机最新预报…');
    let next;
    try {
        next=await readManifest();
    } catch {
        report('读取预报清单失败，请检查本机服务后重试。');
        return;
    }
    if(id!==historyRequest)return;
    if(!next){
        report('本机还没有完整的预报批次，请先更新或导入预报数据。');
        return;
    }

    const previous=historyFrames.length || currentLayer==='satellite' ? null : forecastParams();
    showLocalForecast(next);
    if(previous===forecastParams()){
        report((offlineMode?'已在内网预报批次':'已在本机最新批次')+'，预报截至北京时间 '+bj(next.latest_cycle.end_utc)+'。'
            +(isDataStale()?(offlineMode?'请联系管理员导入新批次。':'请点击左上角「更新」或导入新批次。'):''));
        menu.addEventListener('toggle',()=>report(''),{once:true});
    } else {
        msg.textContent='';
        menu.open=false;
    }
}

function showLocalForecast(next){
    stopPlayback();
    historyFrames=[];
    historyIndex=0;
    dataManifest=next;
    currentHour=null;
    if(currentLayer==='satellite')selectLayer('temperature',document.querySelectorAll('.weather-item')[1]);
    else {configureForecastSlider();updateTime();}
}

function setupUpdates(initial){
    const menu=document.getElementById('updateMenu');
    const label=menu.querySelector('summary span');
    const button=document.getElementById('startUpdate');
    const transfer=document.getElementById('transferPackage');
    const fileInput=document.getElementById('packageFile');
    const historyImport=document.getElementById('historyImport');
    const message=document.getElementById('updateMessage');
    const progress=document.getElementById('updateProgress');
    const product=()=>currentLayer==='satellite'?'satellite':'forecast';
    const action=offlineMode?'更新 / 导入':'更新';
    label.textContent=action;
    if(offlineMode)menu.querySelector('summary').title='设置自动更新或导入天气 ZIP';
    let lastProduct;
    menu.hidden=false;
    if(initial.status==='restart'){
        document.getElementById('updateSource').textContent='请重启本机服务';
        document.getElementById('updateHelp').textContent='关闭旧的启动窗口，重新运行「'+(offlineMode?'内网版/启动内网版':'联网版/启动联网版')+'.bat」后刷新本页。';
        button.hidden=true;
        return;
    }

    function describe(target){
        const sat=target==='satellite';
        document.getElementById('updateSource').textContent=sat?'EUMETSAT · 卫星观测':'NOAA GFS · 全球预报';
        document.getElementById('updateHelp').textContent=sat
            ?'联网获取最新可用的卫星影像，完成后显示最近一次观测。'
            :'联网下载风场、温度、降水等六个图层。校验通过后，自动定位到最接近当前时间的预报。';
        button.textContent=sat?'下载并加载最新卫星图':'下载并加载最新预报';
        transfer.hidden=false;
        transfer.textContent=sat?'一键下载内网卫星包':'一键下载内网预报包';
        if(offlineMode){
            document.getElementById('updateSource').textContent='内网天气更新';
            document.getElementById('updateHelp').textContent='可由服务器自动下载，断网时也能导入天气 ZIP。';
            button.textContent='选择 ZIP 并加载';
            transfer.textContent=sat?'从收件箱加载卫星':'从收件箱加载预报';
        }
        if(lastProduct!==target){
            message.textContent='';
            menu.dataset.state='idle';
        }
        lastProduct=target;
    }

    async function request(target){
        const options={cache:'no-store',signal:AbortSignal.timeout(10000)};
        if(target)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({product:target})});
        const response=await fetch(offlineMode?'/import':'/update',options);
        if(!response.ok)throw Error('更新服务不可用，请检查本机服务后重试。');
        return response.json();
    }

    async function monitor(existing, file=null, save=false){
        const selection=historyRequest;
        const original=product();
        button.disabled=transfer.disabled=historyImport.disabled=true;
        menu.dataset.state='running';
        label.textContent=action+'中';
        message.textContent=file?'正在读取 '+file.name+'…':'正在连接更新服务…';
        try {
            let job=existing;
            if(file){
                const res=await fetch('/import-file',{method:'POST',headers:{'Content-Type':'application/zip'},body:file});
                job=await res.json();
                if(!res.ok)throw Error(job.error || '无法读取文件');
            }else if(!job)job=await request(original);
            const id=job.id;
            describe(original);
            menu.dataset.state='running';
            while(job.status==='running'){
                progress.hidden=false;
                if(job.total){
                    progress.max=job.total;
                    progress.value=job.done;
                }else progress.removeAttribute('value');
                message.textContent=job.message+(job.total?' · '+job.done+' / '+job.total:'');
                await new Promise(resolve=>setTimeout(resolve,1500));
                job=await request();
                if(job.id!==id)throw Error('更新任务已变更，请重新查看。');
            }
            if(job.status!=='ready')throw Error(job.message || '更新已中断，请重试。');
            // A deliberate history selection made during a download takes priority.
            if(save && job.product===original){
                const link=document.createElement('a');
                link.download=original==='satellite'?'satellite.zip':'gfs-batch.zip';
                link.href='/'+link.download;
                link.click();
            }
            const canSwitch=()=>selection===historyRequest && product()===original;
            if(job.product==='history'){
                if(canSwitch()){++historyRequest;showHistory(job.frames);}
                menu.dataset.state='ready';
                message.textContent='已加载 '+job.frames.length+' 个历史时次。';
                return;
            }
            if(canSwitch() && job.product==='forecast'){
                const next=await readManifest();
                if(!next)throw Error('无法加载新预报，请重试。');
                if(canSwitch()){
                    ++historyRequest;
                    document.getElementById('historyMessage').textContent='';
                    showLocalForecast(next);
                }
            }else if(canSwitch()){
                if(!await readSatellite())throw Error('无法加载新卫星影像，请重试。');
                if(canSwitch()){
                    stopPlayback();
                    selectedSatellite='';
                    if(currentLayer!=='satellite')selectLayer('satellite',document.querySelectorAll('.weather-item')[6]);
                    else {updateServiceStatus();satelliteView();}
                }
            }
            menu.dataset.state='ready';
            message.textContent=(job.product==='forecast'?'预报已就绪 · 起报':'卫星图已就绪 · 观测')+'时间 '+bj(job.time)+'（北京）';
            if(save)message.textContent+=' · 请在浏览器下载列表查看 ZIP。';
        }catch(error){
            menu.dataset.state='failed';
            message.textContent=error instanceof TypeError || error.name==='TimeoutError'
                ?'与本机服务失去连接，请检查启动窗口后重试。':error.message;
        }finally{
            progress.hidden=true;
            label.textContent=action;
            button.disabled=transfer.disabled=historyImport.disabled=false;
            if(lastProduct!==product()){
                const text=message.textContent, state=menu.dataset.state;
                describe(product());
                message.textContent=text;menu.dataset.state=state;
            }
        }
    }
    menu.addEventListener('toggle',()=>{if(menu.open && !button.disabled)describe(product());});
    historyImport.hidden=!offlineMode;
    historyImport.onclick=()=>fileInput.click();
    fileInput.onchange=()=>{
        const file=fileInput.files[0];
        if(!file)return;
        fileInput.value='';
        menu.open=true;
        monitor(null,file);
    };
    button.addEventListener('click',()=>offlineMode?fileInput.click():monitor());
    transfer.onclick=()=>monitor(null,null,!offlineMode);
    if(offlineMode){
        const panel=document.getElementById('autoPanel');
        const toggle=document.getElementById('autoWeather');
        const now=document.getElementById('autoNow');
        const status=document.getElementById('autoStatus');
        let timer, sequence=0, active=false, lastCompleted;
        panel.hidden=false;
        function render(job){
            active=!!job.automatic;
            toggle.checked=active;
            now.hidden=!active;
            clearTimeout(timer);
            const auto=job.product==='auto';
            const busy=job.status==='running';
            if(auto)button.disabled=transfer.disabled=historyImport.disabled=busy;
            now.disabled=busy;
            panel.toggleAttribute('data-error',active && auto && job.status==='failed');
            const times=job.times || {};
            const stamps=[times.forecast && '预报起报 '+bj(times.forecast),
                          times.satellite && '卫星观测 '+bj(times.satellite)].filter(Boolean);
            if(!active)status.textContent=busy && auto?'已关闭，正在结束当前请求。':'';
            else if(!auto)status.textContent='已开启自动更新';
            else if(busy)status.textContent=job.message+(job.total?' · '+job.done+' / '+job.total:'');
            else status.textContent=[...stamps,job.message || '已检查，时间为北京时间'].join(' · ');
            if(auto && !busy && job.times && lastCompleted!==job.id){
                lastCompleted=job.id;
                refreshForecast();
            }
            if((busy && auto) || (menu.open && active))timer=setTimeout(()=>sync(),busy?1800:15000);
        }
        async function sync(enabled){
            const id=++sequence;
            clearTimeout(timer);
            if(enabled!==undefined)toggle.disabled=now.disabled=true;
            try{
                const options={cache:'no-store',signal:AbortSignal.timeout(10000)};
                if(enabled!==undefined)Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({automatic:enabled})});
                const res=await fetch('/import',options);
                const job=await res.json();
                if(id!==sequence)return;
                if(!res.ok)throw Error(job.error || '无法修改设置');
                render(job);

            }catch(e){
                if(id!==sequence)return;
                toggle.checked=active;
                now.disabled=false;
                status.textContent=e.message+'，请重新打开菜单核对状态。';
            }finally{if(id===sequence)toggle.disabled=false;}
        }
        toggle.onchange=()=>sync(toggle.checked);
        now.onclick=()=>sync(true);
        menu.addEventListener('toggle',()=>{if(menu.open && !toggle.disabled)sync();});
        render(initial);
    }
    if(initial.status==='running' && initial.product!=='auto')monitor(initial);
}

function selectHistoryFrame(index){
    historyIndex=index;
    const f=historyFrames[index];
    dataManifest={latest_cycle:{key:f.cycle,init_utc:f.init,available_hours:[f.hour],max_hour:f.hour},
        precipitation_intervals:{[f.hour]:f.rain}};
    currentHour=f.hour;
}

// Position tick labels at actual frame indices. The last forecast day uses 3-hour steps.
function drawTimeline() {
    const slider = document.getElementById('timeSlider');
    const ticks = document.getElementById('timeTicks');
    const cycle = dataManifest?.latest_cycle;
    const max = Number(slider.max);
    const selected = Number(slider.value);
    slider.style.setProperty('--progress', (max ? selected/max*100 : 0)+'%');
    const timeAt = index => {
        if (currentLayer==='satellite') return satellite.frames[index]?.time;
        if (historyFrames.length) return historyFrames[index]?.valid;
        const hour = cycle?.available_hours[index];
        return hour == null ? null : Date.parse(cycle.init_utc) + hour*3600000;
    };
    const timestamp = timeAt(selected);
    slider.setAttribute('aria-valuetext',timestamp ? bj(timestamp)+' 北京时间' : '暂无数据');
    for (const button of document.querySelectorAll('.transport button')) {
        button.disabled = slider.disabled;
    }
    const count = Math.min(max+1, Math.max(1, Math.floor(ticks.clientWidth/90)));
    const key=[timeAt(0),timeAt(max),max,count,currentLayer==='satellite',
        historyFrames.length ? 'history' : cycle?.available_hours].join('/');
    if (ticks.dataset.key===key) return;
    ticks.dataset.key=key;
    ticks.replaceChildren();
    if (!timestamp) return;
    let previousDay = '';
    for (let i=0; i<count; i++) {
        const index = count>1 ? Math.round(i*max/(count-1)) : 0;
        const value = timeAt(index);
        if (!value) continue;
        const label = document.createElement('span');
        const date = bj(value);
        const day = date.slice(0,10);
        label.textContent = day===previousDay ? date.slice(11) : date.slice(5);
        previousDay = day;
        label.style.left = (max ? index/max*100 : 0)+'%';
        ticks.append(label);
    }
}

const placeMenu=document.getElementById('placeSearch');
const placeInput=document.getElementById('placeQuery');
const placeResults=document.getElementById('placeResults');
const detailSearch=document.getElementById('searchDetails');
const searchCache=new Map();
function addressType(p){
    if(p.type==='street')return '道路';
    if(['station','stop','bus_stop','platform','bus_station','halt'].includes(p.osm_value))return '车站';
    if(['residential','neighbourhood','quarter'].includes(p.osm_value))return '小区';
    if(['building','office'].includes(p.osm_key))return '建筑';
    if(p.osm_value==='parking')return '停车场';
    return ({district:'街区',city:'城市',locality:'片区',county:'区县'})[p.type] || '地点';
}
let searchRequest;
function cancelSearch(){
    searchRequest?.abort();
    searchRequest=null;
    detailSearch.disabled=false;
}
async function searchAddresses(){
    if(!detailEndpoint)return;
    const query=placeInput.value.normalize('NFKC').trim();
    if(!query){placeInput.focus();return;}
    cancelSearch();
    if(searchCache.has(query)){renderPlaces(searchCache.get(query));return;}
    const controller=searchRequest=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),8500);
    detailSearch.disabled=true;
    placeResults.textContent='正在查找详细地点…';
    try{
        // Only send the submitted text, never the map center.
        const url=new URL(detailEndpoint,location.origin);
        const city=places?.find(([name,,,,isCity])=>isCity && name.length>=2 && query.startsWith(name) && query.length>name.length);
        const keyword=city ? query.slice(city[0].length).replace(/^市/,'').trim() : '';
        url.searchParams.set('q',keyword ? city[0]+' '+keyword : query);
        url.searchParams.set('lang','default');
        url.searchParams.set('limit','15');
        const response=await fetch(url,{signal:controller.signal,referrerPolicy:'no-referrer',credentials:'same-origin'});
        if(!response.ok)throw Error(response.status);
        const data=await response.json();
        if(searchRequest!==controller)return;
        const results=[];
        for(const feature of data.features){
            const p=feature.properties;
            const [lon,lat]=feature.geometry?.coordinates||[];
            if(!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>85||Math.abs(lon)>180)continue;
            const name=p.name || [p.street,p.housenumber].filter(Boolean).join(' ');
            if(!name)continue;
            const address=[...new Set([p.country,p.state,p.city,p.district,p.locality,p.street,p.housenumber])]
                .filter(s=>s && s!==name).join(' · ');
            const kind=addressType(p);
            const zoom=kind==='小区'?16:({country:4,state:6,city:9,county:10,district:13,locality:15,street:16})[p.type] || 17;
            const rank=(name===(keyword||query)?0:2)+(kind==='车站' && !query.endsWith('站')?4:0);
            if(results.some(r=>r.name===name && r.kind===kind && r.address===address))continue;
            results.push({name,address,lat,lon,zoom,kind,rank});
        }
        results.sort((a,b)=>a.rank-b.rank);
        if(!results.length){
            placeResults.textContent='未找到详细地点。试试“城市名 空格 街道或建筑名”。';
            return;
        }
        if(searchCache.size>=40)searchCache.delete(searchCache.keys().next().value);
        searchCache.set(query,results);
        renderPlaces(results);
    }catch{
        if(searchRequest===controller)placeResults.textContent='详细搜索暂不可用，请检查网络或使用本地城市、坐标定位。';
    }finally{
        clearTimeout(timeout);
        if(searchRequest===controller)cancelSearch();
    }
}
detailSearch.onclick=searchAddresses;
let places;
function setSearchPlaces(labels){
    places=labels;
    showPlaces();
}
function showPlaces(){
    cancelSearch();
    if(!places)return;
    const query=placeInput.value.trim().normalize('NFKC').toLowerCase();
    if(!query){
        placeResults.textContent=places.length?'输入地名，或坐标如 39.90, 116.40':'地名库不可用，可输入纬度, 经度';
        return;
    }
    const matches=[];
    const coords=query.split(/\s*,\s*|\s+/);
    if(coords.length===2 && coords.every(s=>/^[+-]?\d+(\.\d+)?$/.test(s))){
        const [lat,lon]=coords.map(Number);
        if(Math.abs(lat)>85 || Math.abs(lon)>180){
            placeResults.textContent='纬度范围为 ±85°，经度范围为 ±180°';
            return;
        }
        matches.push({name:'坐标定位',lat,lon,zoom:9});
    }else{
        const aliases={'中国':'中华人民共和国','韩国':'大韩民国','阿联酋':'阿拉伯联合酋长国'};
        const term=Object.hasOwn(aliases,query)?aliases[query]:query.replace(/(.)市$/,'$1');
        for(const [name,lat,lon,minZoom,city] of places){
            const index=name.toLowerCase().indexOf(term);
            if(index<0)continue;
            matches.push({name,lat,lon,zoom:city?7:Math.max(4,minZoom+1),
                rank:name===query || name===term ? 0 : index===0 ? 1 : 2});
        }
        matches.sort((a,b)=>a.rank-b.rank);
    }
    renderPlaces(matches);
}
function renderPlaces(matches){
    placeResults.replaceChildren();
    for(const {name,lat,lon,zoom,address,kind} of matches.slice(0,8)){
        const button=document.createElement('button');
        const detail=document.createElement('small');
        button.type='button';
        detail.textContent=(kind?kind+' · ':'')+(address || lat.toFixed(2)+'°, '+lon.toFixed(2)+'°');
        if(kind)button.className='address-match';
        button.append(name,detail);
        button.onclick=()=>{
            placeMenu.open=false;
            const latlng=L.latLng(lat,lon);
            const size=map.getSize();
            const shift=size.x<650 && currentLayer!=='satellite' ? Math.max(0,Math.min(size.y/2-171,420-size.y/2)) : 0;
            const center=map.unproject(map.project(latlng,zoom).add([0,shift]),zoom);
            map.setView(center,zoom,{animate:false});
            if(address!==undefined && zoom>=13 && !streetLayer)toggleStreetMap();
            onMapClick({latlng});
            map.getContainer().focus({preventScroll:true});
        };
        placeResults.append(button);
    }
    if(!matches.length)placeResults.textContent=detailEndpoint
        ?'本地无匹配。按回车查询详细地点，建议加上城市名。':'本地无匹配，可输入城市名或坐标。';
}
placeMenu.addEventListener('toggle',()=>{
    if(placeMenu.open){placeInput.focus();placeInput.select();}
    else if(searchRequest){cancelSearch();showPlaces();}
});
placeInput.addEventListener('input',showPlaces);
placeMenu.querySelector('form').onsubmit=e=>{
    e.preventDefault();
    if(placeResults.firstElementChild)placeResults.firstElementChild.click();
    else if(!detailSearch.disabled && !/^[\d.,，+\s-]+$/.test(placeInput.value))searchAddresses();
};
placeMenu.addEventListener('keydown',e=>{
    if(e.isComposing || !['ArrowUp','ArrowDown'].includes(e.key))return;
    e.preventDefault();
    const button=e.target.closest('#placeResults button');
    const next=e.key==='ArrowDown' ? (button?button.nextElementSibling:placeResults.firstElementChild)
        : (button?button.previousElementSibling:placeResults.lastElementChild);
    (next || placeInput).focus();
});
document.addEventListener('keydown', event=>{
    if(event.isComposing)return;
    if(event.key==='/' && !event.ctrlKey && !event.metaKey && !event.target.closest('input,textarea')){
        event.preventDefault();
        placeMenu.open=true;
    }
    if(event.key!=='Escape')return;
    const menu=document.querySelector('.map-tools details[open]');
    if(menu){event.preventDefault();menu.open=false;menu.querySelector('summary').focus();}
    else closePoint();
});
document.addEventListener('pointerdown', event=>{
    const menu=document.querySelector('.map-tools details[open]');
    if(menu && !menu.contains(event.target))menu.open=false;
});
