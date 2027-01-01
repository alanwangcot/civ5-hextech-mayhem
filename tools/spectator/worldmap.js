// The observer's camera lives in this page. Nothing here can move the game's camera.
// A team's view has tiles marked hidden (never explored) or fog (out of sight).
window.CHMWorldMap = function(canvas, mini, api) {
  "use strict";
  const ctx=canvas.getContext("2d"), inset=mini.getContext("2d");
  const ground=document.createElement("canvas"), land=ground.getContext("2d");
  const atlas=new Map(), images=new Map(), flags=new Map(), palettes=new Map();
  const wait=new AbortController(), step=Math.sqrt(3)/2, radius=1/Math.sqrt(3);
  const pitch=.91, slope=.175, clamp=(a,v,b)=>Math.max(a,Math.min(b,v));
  const corners=Array.from({length:6},(_,j)=>[Math.cos(j*Math.PI/3-Math.PI/6)*radius,Math.sin(j*Math.PI/3-Math.PI/6)*radius]);
  const neighbors=[[1,0],[.5,1],[-.5,1],[-1,0],[-.5,-1],[.5,-1]];
  const terrain={grasslands:"#8ea15e",plains:"#b0a15c",coast:"#3d8399",ocean:"#22475f",tundra:"#9b9875",snow:"#d6dcd0",desert:"#cfad74",hidden:"#93a5ab"};
  const specials=new Set("atoll coralreef crater eldorado fountainofyouth fuji geyser gibraltar kingsolomonsmine krakatoa lakevictoria mesa mountkailash mountsinai mountkilimanjaro sripada uluru cerrodepatosi oasis fallout".split(" "));
  const improvements=new Set("academy ancientruins archaeologicaldig barbariancamp brazilwoodcamp camp chateau citadel cityruins customhouse farm feitoria fishingboats fort holysite kasbah landmark lumbermill manufactory mine offshoreplatform oilwell pasture plantation quarry tradingpost".split(" "));
  const tip=document.createElement("div"), banners=[];
  tip.className="cx-tooltip";tip.hidden=true;canvas.after(tip);
  const labels=api.zh?["食物","产能","金币","科技","文化","信仰"]:["Food","Production","Gold","Science","Culture","Faith"];
  const yields=["food","production","gold","science","culture","faith"];
  const aliases={grass:"grasslands",reef:"coralreef",volcano:"krakatoa",fountainyouth:"fountainofyouth",
    solomonsmines:"kingsolomonsmine",customshouse:"customhouse",well:"oilwell",goodyhut:"ancientruins",dig:"archaeologicaldig",
    barbarianencampment:"barbariancamp",barringercrater:"crater",greatbarrierreef:"coralreef",rockofgibraltar:"gibraltar",
    mtfuji:"fuji",mtkailash:"mountkailash",mtsinai:"mountsinai",kilimanjaro:"mountkilimanjaro",potosi:"cerrodepatosi"};
  let world,players,cities,occupied,width=1,height=1,dpr=1,scale=100,zoomLevel=1;
  let camera={u:0,v:0},travel,drag,hover,raf=0,dirty=true,disposed=false,showYields=true,resources=true;
  const units=new Map(), aircraft=new Map(), impacts=[];
  const unitKey=u=>u.owner+"/"+u.id;
  const pos=(x,y)=>({u:x+(y&1)*.5,v:-y*step});
  const nearby=(u,base=camera.u)=>world.wrapX ? u+Math.round((base-u)/world.width)*world.width : u;
  const idAt=(x,y)=>y*world.width+x;
  function offset(u,v) {
    const y=Math.round(-v/step);
    let x=Math.round(u-(y&1)*.5);
    if(world.wrapX)x=(x%world.width+world.width)%world.width;
    return x>=0&&x<world.width&&y>=0&&y<world.height ? world.plots[idAt(x,y)] : null;
  }
  // The same shallow perspective projects GL vertices, labels and the inverse pointer.
  function project(u,v,z=0) {
    const dy=(v-camera.v)*scale, k=scale/(1-dy*slope/height);
    return [width/2+(u-camera.u)*k,height/2+((v-camera.v)*pitch-z)*k,k];
  }
  function unproject(x,y) {
    const dy=y-height/2,dv=dy/(pitch+dy*slope/height);
    return {u:camera.u+(x-width/2)*(1-dv*slope/height)/scale,v:camera.v+dv/scale};
  }
  function tileAt(x,y) {
    const {u,v}=unproject(x,y);
    let best,dist=Infinity;
    for(const sign of [-1,0,1]) {
      const p=offset(u,v+sign*step);
      if(!p)continue;
      const a=pos(p.i%world.width,Math.floor(p.i/world.width)), d=(nearby(a.u,u)-u)**2+(a.v-v)**2;
      if(d<dist){dist=d;best=p}
    }
    return dist<.34?best:null;
  }
  function palette(id) {
    if(!palettes.has(id)) {
      const p=players?.get(id);
      const fg=p?.color || "#f8e6b4",bg=p?.secondary || (id===63?"#782c25":"#2d5667");
      palettes.set(id,{fg,bg});
    }
    return palettes.get(id);
  }
  function art(kind,id) {
    if(id==null||id<0)return null;
    const key=kind+"/"+id;
    if(!images.has(key)) {
      const src=api.art(kind,id);
      images.set(key,null);
      if(src){
        const image=new Image();
        image.onload=()=>{if(!disposed){images.set(key,image);request(true)}};
        image.src=src;
      }
    }
    return images.get(key);
  }
  function type(kind,id) {
    if(id==null||id<0)return "";
    const key=(api.type(kind,id)||"").replace(/^[A-Z]+_/,"").replace(/_/g,"").toLowerCase();
    return aliases[key] || key;
  }
  const rgb=hex=>[1,3,5].map(n=>parseInt(hex.slice(n,n+2),16)/255);
  function request(repaint=false) {
    if(disposed)return;
    dirty=dirty||repaint;
    if(!raf&&world&&canvas.clientWidth)raf=requestAnimationFrame(draw);
  }

  // One textured terrain mesh and a second pass of ground-anchored relief.
  // A tile's raised centre shares the adjoining tiles' flat outer vertices.
  function makeGPU() {
    const surface=document.createElement("canvas");
    const gl=surface.getContext("webgl",{antialias:false,alpha:false,depth:false,powerPreference:"low-power"});
    if(!gl || gl.getParameter(gl.MAX_TEXTURE_SIZE)<2048)return null;
    surface.addEventListener("webglcontextlost",()=>{gpu=null;request(true)},{signal:wait.signal});
    const program=gl.createProgram();
    function shader(kind,code){
      const stage=gl.createShader(kind);
      gl.shaderSource(stage,code);gl.compileShader(stage);gl.attachShader(program,stage);gl.deleteShader(stage);
    }
    shader(gl.VERTEX_SHADER,`
      attribute vec3 aPosition;
      attribute vec2 aUV;
      attribute vec4 aTint;
      uniform vec2 uSize;
      uniform vec3 uEye;
      varying vec2 uv;
      varying vec4 tint;
      void main() {
        vec3 p=vec3(aPosition.xy-uEye.xy,aPosition.z)*uEye.z;
        float w=1.0-p.y*${slope}/uSize.y;
        gl_Position=vec4(2.0*p.x/uSize.x,2.0*(p.z-${pitch}*p.y)/uSize.y,0.0,w);
        uv=aUV;
        tint=aTint;
      }`);
    shader(gl.FRAGMENT_SHADER,`
      precision mediump float;
      varying vec2 uv;
      varying vec4 tint;
      uniform sampler2D tex;
      void main() {
        vec4 t=texture2D(tex,uv);
        gl_FragColor=vec4(mix(t.rgb,tint.rgb*t.a,tint.a),t.a);
      }`);
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))return null;
    gl.useProgram(program);
    const eye=gl.getUniformLocation(program,"uEye"),size=gl.getUniformLocation(program,"uSize");
    gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,2048,2048,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);
    gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,256,256,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(256*256*4).fill(255));
    gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
    for(const [name,length,offset] of [["aPosition",3,0],["aUV",2,3],["aTint",4,5]]) {
      const i=gl.getAttribLocation(program,name);
      gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,length,gl.FLOAT,false,36,offset*4);
    }
    let data=new Float32Array(0),cursor=0,mipsDirty=true;
    function sprite(img) {
      if(!atlas.has(img)) {
        const slot=atlas.size+1,x=slot%8*256,y=Math.floor(slot/8)*256;
        gl.texSubImage2D(gl.TEXTURE_2D,0,x,y,gl.RGBA,gl.UNSIGNED_BYTE,img);
        atlas.set(img,[x+2,y+2,img.width-4,img.height-4]);
        mipsDirty=true;
      }
      return atlas.get(img);
    }
    function put(u,v,z,s,t,c,a){
      data[cursor++]=u;data[cursor++]=v;data[cursor++]=z;
      data[cursor++]=s/2048;data[cursor++]=t/2048;
      data[cursor++]=c[0];data[cursor++]=c[1];data[cursor++]=c[2];data[cursor++]=a;
    }
    const flat=[128,128,0,0],quad=[[-1,-1],[1,-1],[1,1],[-1,-1],[1,1],[-1,1]],clear=[0,0,0];
    function render(tiles){
      if(surface.width!==ground.width||surface.height!==ground.height){
        surface.width=ground.width;surface.height=ground.height;gl.viewport(0,0,surface.width,surface.height);
      }
      gl.clearColor(.05,.14,.18,1);gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(size,width,height);gl.uniform3f(eye,camera.u,camera.v,scale);
      cursor=0;
      if(data.length<tiles.length*36*9)data=new Float32Array((tiles.length+64)*36*9);
      for(const t of tiles){
        const [x,y,w,h]=t.base?sprite(t.base):flat;
        const c=t.base?t.tint:rgb(terrain[t.type]),a=t.base?t.alpha:1;
        const expand=1+.95/scale;
        for(let j=0;j<6;j++){
          put(t.u,t.v,t.rise,x+w*.5,y+h*.5,c,a);
          for(let n=j;n<=j+1;n++){
            const [dx,dy]=corners[n%6];
            put(t.u+dx*expand,t.v+dy*expand,0,x+w*(.5+dx*.83),y+h*(.5+dy*.83),c,a);
          }
        }
      }
      for(const t of tiles)for(const [img,s,rise] of t.detail) {
        const [x,y,w,h]=sprite(img);
        for(const [dx,dy] of quad)put(t.u+dx*s/2,t.v+dy*s/2,rise*(1-dy),x+(dx+1)*w/2,y+(dy+1)*h/2,clear,0);
      }
      if(mipsDirty){gl.generateMipmap(gl.TEXTURE_2D);mipsDirty=false}
      gl.bufferData(gl.ARRAY_BUFFER,data.subarray(0,cursor),gl.DYNAMIC_DRAW);
      gl.drawArrays(gl.TRIANGLES,0,cursor/9);
      land.drawImage(surface,0,0,width,height);
    }
    render.destroy=()=>gl.getExtension("WEBGL_lose_context")?.loseContext();
    return render;
  }
  let gpu=makeGPU();
  function outline(pts) {
    const path=new Path2D();
    path.moveTo(...pts[0]);for(let i=1;i<pts.length;i++)path.lineTo(...pts[i]);path.closePath();
    return path;
  }
  function stroke(c,path,color,w) {c.strokeStyle=color;c.lineWidth=w;c.stroke(path)}
  function image(c,img,x,y,size) {
    if(img)c.drawImage(img,x-size/2,y-size/2,size,size);
  }
  function fallback(tiles) {
    land.fillStyle="#10262d";land.fillRect(0,0,width,height);
    for(const t of tiles){
      land.save();land.clip(outline(t.points));
      const [x,y,s]=t.screen;
      land.fillStyle=terrain[t.type];land.fillRect(x-s,y-s,2*s,2*s);
      image(land,t.base,x,y,1.23*s);
      land.fillStyle=t.tintHex;land.globalAlpha=t.alpha;land.fillRect(x-s,y-s,2*s,2*s);
      land.restore();
    }
    for(const t of tiles)for(const [img,s,rise] of t.detail) {
      const [x,y,k]=t.screen;image(land,img,x,y-rise*k,s*k);
    }
  }
  function collect() {
    const top=unproject(0,0),bottom=unproject(0,height);
    const list=[],margin=Math.ceil(Math.abs(top.u-camera.u))+2;
    for(let y=Math.min(world.height-1,Math.ceil(-top.v/step)+1);y>=Math.max(0,Math.floor(-bottom.v/step)-1);y--){
      for(let i=-margin;i<=margin;i++) {
        const u=Math.floor(camera.u)+i+(y&1)*.5,v=-y*step;
        const p=offset(u,v);
        if(!p)continue;
        const screen=project(u,v);
        if(screen[0]<-screen[2]||screen[0]>width+screen[2])continue;
        if(p.hidden){
          list.push({p,u,v,screen,points:corners.map(([dx,dy])=>project(u+dx,v+dy).slice(0,2)),owner:null,base:null,
            type:"hidden",rise:0,tint:rgb(terrain.hidden),tintHex:terrain.hidden,alpha:1,detail:[]});
          continue;
        }
        const f=type("feature",p.feature),raw=type("terrain",p.terrain);
        const name=Object.hasOwn(terrain,raw)?raw:p.kind===3?"ocean":"plains";
        const detail=[],relief=(key,w,h)=>{
          const img=art("terrain",key);
          if(img)detail.push([img,w,h]);
        };
        if(p.kind===0)relief(name==="snow"?"mountainsonsnow":"mountains",1.11,.098);
        if(p.kind===1)relief(name==="snow"?"hillsonsnow":name==="tundra"?"hillsontundra":"hills",1.04,.046);
        if(f==="forest"||f==="jungle")relief(f==="forest"&&name==="plains"?"forestonplains":f,p.kind===1 ? .82:.98,.056);
        else if(["marsh","floodplains","ice"].includes(f))relief(f,.97,.01);
        else if(specials.has(f))relief(f,1,.06);
        const owner=p.owner>=0?palette(p.owner):null;
        const tintHex=owner?.bg || terrain[name], alpha=owner ? .13:p.kind===3 ? .34:.1;
        const points=corners.map(([dx,dy])=>project(u+dx,v+dy).slice(0,2));
        list.push({p,u,v,screen,points,owner,base:art("terrain","terrainhex"+name),type:name,rise:p.kind===1 ? .05:0,
          tint:rgb(tintHex),tintHex,alpha,detail});
      }
    }
    return list;
  }
  function markings(tiles) {
    const grid=new Path2D(),coast=new Path2D(),rivers=new Path2D(),roads=new Path2D(),rails=new Path2D(),borders=new Map();
    const z=clamp(.4,scale/148,1.45);
    for(const {p,u,v,points,screen,owner} of tiles){
      if(p.hidden)continue;
      const [x,y]=screen;
      const route=p.route>=0&&type("route",p.route)==="railroad"?rails:roads;
      let exits=0;
      for(let j=0;j<6;j++){
        const [du,dv]=neighbors[j],q=offset(u+du,v+dv*step);
        const [a,b]=points[j],[c,d]=points[(j+1)%6];
        if(j<3){
          grid.moveTo(a,b);grid.lineTo(c,d);
          if(p.rivers&(1<<j)){
            const dx=c-a,dy=d-b;
            rivers.moveTo(a,b);
            rivers.bezierCurveTo(a+dx*.4+dy*.12,b+dy*.4-dx*.12,c-dx*.4-dy*.11,d-dy*.4+dx*.11,c,d);
          }
        }
        if(q&&!q.hidden&&p.kind===3&&q.kind!==3){coast.moveTo(a,b);coast.lineTo(c,d)}
        if(owner&&q?.owner!==p.owner){
          if(!borders.has(p.owner))borders.set(p.owner,new Path2D());
          const path=borders.get(p.owner);
          path.moveTo(a+(x-a)*.049,b+(y-b)*.049);
          path.lineTo(c+(x-c)*.049,d+(y-d)*.049);
        }
        if(p.route>=0&&q?.route>=0){
          const k=(p.routePillaged||q.routePillaged) ? .34:.52;
          const [sx,sy]=project(u+du*k,v+dv*step*k);
          route.moveTo(x,y);route.lineTo(sx,sy);exits++;
        }
      }
      if(p.route>=0&&!exits){route.moveTo(x-15*z,y);route.lineTo(x+15*z,y)}
    }
    land.lineJoin=land.lineCap="round";
    stroke(land,grid,"#0d282f76",1.5*z);
    stroke(land,coast,"#86cdd951",16*z);
    stroke(land,coast,"#9dcfcfcb",6*z);
    stroke(land,coast,"#fff2bbce",2*z);
    stroke(land,rivers,"#243e36a8",13*z);
    stroke(land,rivers,"#255365",9*z);
    stroke(land,rivers,"#6996a7",6*z);
    stroke(land,rivers,"#c2e8dbb0",2*z);
    for(const path of [roads,rails]){
      const rail=path===rails;
      stroke(land,path,"#36241094",(rail?8:6)*z);
      stroke(land,path,rail?"#252a29":"#d3ae7e",4*z);
      land.setLineDash([3*z,6*z]);
      stroke(land,path,rail?"#a1a2a1":"#8f6535",2*z);
      land.setLineDash([]);
    }
    for(const [id,path] of borders) {
      const {fg,bg}=palette(id);
      stroke(land,path,"#0a1621a6",9*z);
      stroke(land,path,bg,7*z);stroke(land,path,fg,2.5*z);
    }
  }
  function box(c,x,y,w,h,r,fill,border,line=1) {
    c.beginPath();c.roundRect(x,y,w,h,r);
    c.fillStyle=fill;c.fill();
    if(border){c.strokeStyle=border;c.lineWidth=line;c.stroke()}
  }
  function circle(c,x,y,r,fill,border,width=1) {
    c.beginPath();c.arc(x,y,r,0,Math.PI*2);
    c.fillStyle=fill;c.fill();
    if(border){c.strokeStyle=border;c.lineWidth=width;c.stroke()}
  }
  function text(c,value,x,y,size,color="#fff0c7",max=400) {
    c.font='650 '+size+'px "Microsoft YaHei UI","Segoe UI",sans-serif';
    c.textAlign="center";c.textBaseline="middle";
    c.fillStyle=color;c.fillText(value,x,y,max);
  }
  function details(t) {
    const {p,screen:[x,y,k]}=t, city=cities.get(p.i), w=Math.min(k,200),busy=occupied.has(p.i);
    if(city){
      const size=city.population>13?"large":city.population>5?"medium":"small";
      image(land,art("terrain","ancientafrica"+size+"city"),x,y,k*.72);
    }else if(p.improvement>=0 && k>38) {
      const name=type("improvement",p.improvement);
      const asset=improvements.has(name)?art("terrain",name):art("improvement",p.improvement);
      const sx=x+(busy ? .32*w:0),sy=y-(busy ? .115*w:0);
      image(land,asset,sx,sy,w*(busy ? .35:name==="farm" ? .60:.46));
      if(p.pillaged){
        circle(land,sx+w*.136,sy-w*.122,10,"#852914","#ebbd8e");
        text(land,"×",sx+w*.136,sy-w*.122,16);
      }
    }
    if(resources&&p.resource>=0&&k>=57){
      const r=clamp(8,.1*w,17),a=x-w*.31,b=y+w*(showYields ? .1:.17);
      const resource=art("resource",p.resource);
      if(resource){
        circle(land,a,b,r+1,"#09232ae8","#e2cc91",1.2);
        image(land,resource,a,b,1.72*r);
      }
    }
    if(showYields&&p.yields&&k>=55){
      const active=p.yields.map((n,i)=>n>0?[i,n]:null).filter(Boolean);
      if(!active.length)return;
      const size=clamp(9,k*.117,19),n=Math.min(3,active.length);
      const rows=Math.ceil(active.length/n),h=size*1.2;
      // A common lower lane keeps adjacent yields aligned even when troops arrive.
      const dy=y+k*.348-(rows-1)*h*.5;
      box(land,x-size*n,dy-h/2,2*n*size,rows*h,4,"#091f25dc");
      active.forEach(([i,num],idx)=>{
        const dx=x+size*(2*(idx%n)+1-n),ly=dy+Math.floor(idx/n)*h;
        image(land,art("yield",yields[i]),dx-.44*size,ly,size);
        text(land,num,dx+size*.48,ly,size*.86,"#fffdf4",size);
      });
    }
  }
  // Clouds cover what a team has never explored. Each puff reaches past its tile.
  const puff=document.createElement("canvas");
  function cloud() {
    puff.width=puff.height=128;
    const c=puff.getContext("2d");
    for(const [x,y,r,a] of [[64,66,60,.55],[42,58,36,.5],[86,56,38,.5],[62,84,36,.4]]){
      const g=c.createRadialGradient(x,y,1,x,y,r);
      g.addColorStop(0,"rgba(236,242,243,"+a+")");g.addColorStop(.55,"rgba(214,225,228,"+a*.7+")");g.addColorStop(1,"rgba(200,214,218,0)");
      c.fillStyle=g;c.fillRect(0,0,128,128);
    }
  }
  function haze(tiles) {
    const fog=new Path2D();
    for(const t of tiles)if(t.p.fog)fog.addPath(outline(t.points));
    land.fillStyle="#0a1a2394";land.fill(fog);
    if(!tiles.some(t=>t.p.hidden))return;
    if(puff.width!==128)cloud();
    for(const {p,screen:[x,y,k]} of tiles)if(p.hidden){
      const n=(p.i*7919)%97/97, size=k*(1.55+n*.35);
      land.drawImage(puff,x-size/2+(n-.5)*k*.3,y-size/2+((p.i*31)%53/53-.5)*k*.24,size,size*.92);
    }
  }
  function paint() {
    const tiles=collect();
    if(gpu)gpu(tiles);else fallback(tiles);
    markings(tiles);
    const shade=land.createRadialGradient(width*.5,height*.45,.16*height,width*.5,height*.45,.58*Math.hypot(width,height));
    shade.addColorStop(0,"#08162100");shade.addColorStop(.68,"#0816212c");shade.addColorStop(1,"#0616238f");
    land.fillStyle=shade;land.fillRect(0,0,width,height);
    for(const t of tiles)if(!t.p.hidden)details(t);
    haze(tiles);
    dirty=false;
  }
  function health(x,y,w,hp,total) {
    const f=clamp(0,hp/total,1);
    box(ctx,x-w/2-1,y,w+2,6,2,"#0d1521");
    if(f)box(ctx,x-w/2,y+1,w*f,4,1,f>.65?"#95e478":f>.33?"#ffd052":"#ff6658");
  }
  function cityBar(x,y,h,fraction,color,border) {
    const w=h*.14, filled=h*.8*clamp(0,fraction,1);
    box(ctx,x,y-h*.4,w,h*.8,1,"#060f16",border);
    ctx.fillStyle=color;
    ctx.fillRect(x,y+h*.4-filled,w,filled);
  }
  const plane=new Path2D("M0 -10 Q1.5 -10 1.5 -6 L1.5 -2 9 3 9 5 1.5 2 1 7 4 9 4 10 0 9 -4 10 -4 9 -1 7 -1.5 2 -9 5 -9 3 -1.5 -2 -1.5 -6 Q-1.5 -10 0 -10Z");
  function airBadge(base,i,left,y,h) {
    const planes=aircraft.get(base);
    if(!planes)return;
    const count=String(planes.length),w=h*(1.25+.44*count.length);
    banners.push({i,base,y,h,left,right:left+w});
    box(ctx,left,y-h/2,w,h,h/2,"#102737","#d5b777",1.25);
    ctx.save();
    ctx.translate(left+h*.51,y);ctx.rotate(.55);ctx.scale(h*.04,h*.04);
    ctx.fillStyle="#bdeaff";ctx.fill(plane);
    ctx.restore();
    text(ctx,count,left+(w+h*.82)/2,y+h*.04,h*.66,"#fff3d1",w-h);
  }
  function banner(c,x,y,k) {
    const {fg,bg}=palette(c.owner);
    if(k<39){circle(ctx,x,y,4,bg,fg,1.5);return}
    const compact=k<77,h=clamp(18,k*.28,40);
    const faith=c.majority>=0?h*.82:0, producing=c.item>=0;
    const eta=c.cost>0&&c.productionTurns>0?String(c.productionTurns):"";
    const etaWidth=eta?h*(.16+.31*eta.length):0;
    const growth=c.growthTurns>0?String(Math.min(99,c.growthTurns)):"";
    const turnsWidth=growth?h*(.16+.31*growth.length):0;
    const food=c.foodNeeded>0?h*.28+turnsWidth:0;
    const w=clamp(62,k*1.13,190)+food+faith, work=producing?h*(c.cost>0?1.28:1)+etaWidth:0;
    const left=x-(w+work)/2, right=left+w, end=right+work;
    const symbolX=left+h+food+faith/2;
    y-=k*(showYields ? .20:.39);
    const i=idAt(c.x,c.y);
    banners.push({i,y,h,left,right:end,symbolX,faith});
    airBadge(i,i,x+h*(compact ? .12:1.24),y-h*.87,h*.77);
    box(ctx,left-1,y-h/2+2,w+work+2,h+2,h/2,"#0c1117b0");
    box(ctx,left,y-h/2,w+work,h,h/2,bg,fg,1.6);
    if(!compact&&c.strength){
      const civ=players.get(c.owner)?.civ;
      box(ctx,x-h*1.18,y-h*1.25,h*2.36,h*.77,h*.35,"#12222bf5","#cbaa6b");
      if(civ>=0)image(ctx,art("civ",civ),x-h*.79,y-h*.87,h*.68);
      image(ctx,art("yield","strength"),x-h*.12,y-h*.87,h*.46);
      text(ctx,Math.floor(c.strength),x+h*.57,y-h*.87,h*.49,"#fff1ce",h*.88);
    }
    box(ctx,left+h,y-h*.37,w-h-2,h*.74,h*.3,"#081a23ac");
    text(ctx,String(c.population??"?"),left+h*.51,y,h*.57,fg,h*.75);
    if(food){
      cityBar(left+h*1.07,y,h,c.foodStored/c.foodNeeded,"#9ddd43","#6b9450");
      if(growth)text(ctx,growth,left+h+food-turnsWidth/2,y+h*.1,h*.5,"#bcf867",turnsWidth-h*.08);
    }
    text(ctx,c.name+(c.capital?" ★":""),left+(w+h+food+faith)/2,y,h*.55,"#fff6d9",w-h*1.19-food-faith);
    const symbol=faith&&art("religion",c.majority);
    if(symbol){
      // Religion textures are tightly cropped. Keep narrow crosses and bolts upright.
      const scale=h*.64/Math.max(symbol.naturalWidth,symbol.naturalHeight);
      const sw=symbol.naturalWidth*scale, sh=symbol.naturalHeight*scale;
      ctx.save();
      ctx.shadowColor="#000";ctx.shadowOffsetY=1;ctx.shadowBlur=1;
      ctx.drawImage(symbol,symbolX-sw/2,y-sh/2,sw,sh);
      ctx.restore();
    }
    if(producing){
      box(ctx,right,y-h/2,work,h,[2,h/2,h/2,2],"#162732","#d5b777",1.4);
      if(c.cost>0){
        if(eta)text(ctx,eta,right+etaWidth/2,y+h*.1,h*.5,"#ffd074",etaWidth-h*.08);
        cityBar(right+etaWidth+h*.07,y,h,(c.progress+(c.productionBonus||0))/c.cost,"#ffbe48","#96774d");
      }
      circle(ctx,end-h*.5,y,h*.51,"#101c25","#e6c787",1.6);
      image(ctx,art(c.kind,c.item)||art("yield","production"),end-h*.5,y,h*.96);
    }
    if(c.hp<c.maxHp)health(left+w/2,y+h/2-1,w*.75,c.hp,c.maxHp);
  }
  function flag(type,color) {
    const key=type+"."+color;
    if(flags.has(key))return flags.get(key);
    const img=art("flag",type);
    if(!img)return null;
    const cut=document.createElement("canvas");
    cut.width=cut.height=64;
    const c=cut.getContext("2d");
    c.drawImage(img,0,0,64,64);c.globalCompositeOperation="source-in";
    c.fillStyle=color;c.fillRect(0,0,64,64);flags.set(key,cut);return cut;
  }
  function badge(u,x,y,k,slot,inCity,hovered) {
    const {fg,bg}=palette(u.owner);
    let r=clamp(6,k*.207,36)*(slot ? .68:1);
    if(k<40){if(!slot&&!inCity)circle(ctx,x,y,4,bg,fg,1.5);return}
    if(slot){x+=slot*r*1.95;y+=r*1.56}
    else if(inCity){x+=k*.22;y+=k*.05}
    else if(u.hp<u.maxHp)y-=r*(showYields ? .16:.31);
    if(showYields)r*=.86;
    if(hovered)r*=1.08;
    const shade=ctx.createRadialGradient(x-.27*r,y-.39*r,1,x,y,r);
    shade.addColorStop(0,"#ffffff36");shade.addColorStop(.57,"#ffffff00");shade.addColorStop(1,"#06091350");
    const rect=u.civilian, angle=u.embarked ? .32:.51;
    const shape=(dy,pad,fill,stroke,w)=>{
      if(rect||u.embarked)box(ctx,x-r-pad,y-r-pad+dy,2*(r+pad),2*(r+pad),r*angle,fill,stroke,w);
      else circle(ctx,x,y+dy,r+pad,fill,stroke,w);
    };
    shape(3,2,"#0d171d8f");
    shape(0,1,"#121c20","#0009");
    shape(0,-1,bg,fg,clamp(1.3,.088*r,3.2));
    shape(0,-2,shade);
    const symbol=flag(u.type,fg);
    if(symbol){
      image(ctx,flag(u.type,"#050b0b8c"),x+1,y+1.5,r*1.42);
      image(ctx,symbol,x,y,r*1.42);
    }else{
      const unit=art("unit",u.type);
      if(unit)image(ctx,unit,x,y,r*1.66);
      else text(ctx,u.civilian?"◆":"⚔",x,y,r,fg);
    }
    if((u.hp<u.maxHp||hovered)&&!(inCity&&showYields)){
      health(x,y+r+2,r*1.94,u.hp,u.maxHp);
      if(!slot&&k>=90&&!showYields){
        const h=clamp(12,r*.63,18);
        box(ctx,x-h,y+r+7,h*2,h,3,"#101c24ed");
        text(ctx,u.hp,x,y+r+7+h*.5,h*.86,"#fff5ce",1.85*h);
      }
    }
    airBadge(unitKey(u),idAt(u.x,u.y),x+r*.70,y+r*.47,clamp(14,k*.19,26));
  }
  const atlasMap=document.createElement("canvas"), overview=atlasMap.getContext("2d");
  let miniDirty=true;
  function minimap() {
    const w=mini.width,h=mini.height;
    if(!w||!h)return;
    const sx=w/(world.width+.5),sy=h/world.height;
    const locate=(u,v)=>[(u+.5)*sx,(world.height-.5+v/step)*sy];
    if(miniDirty){
      if(atlasMap.width!==w||atlasMap.height!==h){atlasMap.width=w;atlasMap.height=h}
      overview.fillStyle="#163344";overview.fillRect(0,0,w,h);
      for(const p of world.plots){
        const x=p.i%world.width,y=Math.floor(p.i/world.width);
        const u=x+(y&1)*.5,v=-y*step;
        const [a,b]=locate(u,v);
        overview.fillStyle=p.hidden?"#8d9ea4":p.owner>=0?(players.get(p.owner)?.minor?"#484746":palette(p.owner).bg)
          :p.kind===3?(type("terrain",p.terrain)==="coast"?"#2d5d68":"#153343")
          :p.kind===0?"#b0ac96":type("terrain",p.terrain)==="desert"?"#ac985f":"#637967";
        overview.fillRect(a-sx*.55,b-sy*.56,sx*1.14,sy*1.13);
        if(p.fog){overview.fillStyle="#0a1a2380";overview.fillRect(a-sx*.55,b-sy*.56,sx*1.14,sy*1.13)}
      }
      for(const c of world.cities){
        const p=pos(c.x,c.y),[x,y]=locate(p.u,p.v);
        const minor=players.get(c.owner)?.minor,cap=c.capital&&!minor;
        const r=clamp(1,Math.min(sx,sy)*.42,2.4*dpr)*(cap?1.67:1);
        circle(overview,x,y,r,cap?"#ffda71":minor?"#b4b5ad":"#fff6db","#0d1a23",dpr*.8);
      }
      miniDirty=false;
    }
    inset.drawImage(atlasMap,0,0);
    const frame=[[0,0],[width,0],[width,height],[0,height]].map(([x,y])=>unproject(x,y));
    const wrap=world.wrapX?Math.round(camera.u/world.width):0;
    for(const j of world.wrapX?[wrap-1,wrap,wrap+1]:[0]){
      const view=outline(frame.map(p=>locate(p.u-j*world.width,p.v)));
      inset.fillStyle="#fff6dc18";inset.fill(view);
      stroke(inset,view,"#0f1e24df",3.4*dpr);stroke(inset,view,"#fff6d3",1.45*dpr);
    }
  }
  function screenPoint(p) {
    const [x,y,k]=project(nearby(p.u),p.v);
    if(x < -k||x>width+k||y< -k||y>height+k)return null;
    return [x,y,k];
  }
  function unitPosition(unit,now) {
    if(!unit.move)return unit.end;
    const age=clamp(0,(now-unit.move.time)/270,1);
    if(age===1){unit.move=null;return unit.end}
    const q=age*age*(3-2*age);
    return {u:unit.move.u+q*(unit.end.u-unit.move.u),v:unit.move.v+q*(unit.end.v-unit.move.v)};
  }
  function drawUnits(now) {
    banners.length=0;
    let moving=false;
    const groups=new Map();
    for(const unit of units.values()){
      const loc=unitPosition(unit,now),point=screenPoint(loc);
      if(!point)continue;
      if(unit.move)moving=true;
      const tile=idAt(unit.data.x,unit.data.y);
      if(!groups.has(tile))groups.set(tile,[]);
      groups.get(tile).push({point,u:unit.data});
    }
    for(const [tile,group] of groups){
      if(group.length>1)group.sort((a,b)=>Number(aircraft.has(unitKey(b.u)))-Number(aircraft.has(unitKey(a.u)))
        ||Number(a.u.civilian)-Number(b.u.civilian));
      const {point:[x,y,k]}=group[0];
      // Keep the second flag clear of the aircraft count on the right.
      const side=group.length>1&&aircraft.has(unitKey(group[0].u)) ? -1:1;
      group.slice(0,2).forEach(({point,u},i)=>badge(u,...point,i*side,cities.has(tile),hover?.i===tile));
      if(group.length>2&&k>48){
        const r=clamp(9,k*.077,13),left=x-(side<0 ? k*.42+r:r*2);
        circle(ctx,left,y+r,r,"#0a2631","#d5c39f");
        text(ctx,"+"+(group.length-2),left,y+r,r,"#fff",2*r);
      }
    }
    for(const city of world.cities){
      const point=screenPoint(pos(city.x,city.y));
      if(point)banner(city,...point);
    }
    return moving;
  }
  function drawHits(now) {
    const count=new Map();
    for(let i=impacts.length-1;i>=0;i--){
      const h=impacts[i],age=(now-h.start)/1650;
      if(age>1){impacts.splice(i,1);continue}
      const uv=pos(h.x,h.y),point=screenPoint(uv);
      if(!point)continue;
      const [x,y,k]=point,tile=idAt(h.x,h.y),slot=count.get(tile)||0;
      count.set(tile,slot+1);
      ctx.save();
      if(!slot){
        const hex=outline(corners.map(([dx,dy])=>project(nearby(uv.u)+dx,uv.v+dy)));
        ctx.globalAlpha=1-age;ctx.fillStyle="#f35a353c";ctx.fill(hex);
        stroke(ctx,hex,"#ff9c4f",clamp(2,k*.035,5));
        circle(ctx,x,y,k*(.27+age*.28),"transparent","#ffdc8e",2);
      }
      ctx.globalAlpha=Math.min(1,(1-age)*4);
      const size=clamp(13,k*.157,24), dx=x+size*1.38,dy=y-(.5+slot)*size-(h.city?k*.6:0)-age*36;
      box(ctx,dx-size*1.22,dy-size*.58,size*2.44,size*1.16,5,"#602212ee","#f4ae6c");
      text(ctx,"−"+h.amount,dx,dy,size*.89,"#fff4cd",size*2.35);
      ctx.restore();
    }
  }
  function draw(now) {
    raf=0;
    if(disposed||!world||!canvas.clientWidth||!canvas.clientHeight)return;
    if(travel) {
      const progress=clamp(0,(now-travel.time)/travel.ms,1),q=progress*progress*(3-2*progress);
      camera.u=travel.a.u+(travel.b.u-travel.a.u)*q;
      camera.v=travel.a.v+(travel.b.v-travel.a.v)*q;
      if(progress===1)travel=null;
      dirty=true;
    }
    if(dirty)paint();
    ctx.drawImage(ground,0,0,width,height);
    if(hover){
      const p=pos(hover.i%world.width,Math.floor(hover.i/world.width));
      const border=outline(corners.map(([a,b])=>project(nearby(p.u)+a,p.v+b)));
      stroke(ctx,border,"#fff2afc0",2);
    }
    const moving=drawUnits(now);
    drawHits(now);minimap();
    if(moving||impacts.length||travel)request();
  }
  function focus(x,y,instant=false) {
    if(!world)return;
    const b=pos(x,y);
    b.u=nearby(b.u);inspect(null);
    const distance=Math.hypot(b.u-camera.u,b.v-camera.v);
    if(instant||distance<.03||matchMedia("(prefers-reduced-motion: reduce)").matches){
      camera=b;travel=null;
    }else travel={a:{...camera},b,time:performance.now(),ms:clamp(240,220+distance*21,595)};
    request(true);
  }
  let oldTiles=[],oldCities=[],oldTurn=0,oldMs=0;
  function update(next) {
    const reset=!world||next.turn<oldTurn||next.ms<oldMs||next.width!==world.width||next.height!==world.height;
    const now=performance.now();
    world=next;oldTurn=world.turn;oldMs=world.ms;
    const changed=reset||oldCities.length!==world.cities.length||world.cities.some((c,i)=>{
      const a=oldCities[i];return !a||a.x!==c.x||a.y!==c.y||a.owner!==c.owner||a.population!==c.population;
    })||world.plots.some((p,i)=>p!==oldTiles[i]);
    if(changed){miniDirty=true;oldTiles=world.plots.slice();oldCities=world.cities.slice()}
    players=new Map(world.players.map(p=>[p.id,p]));palettes.clear();
    cities=new Map(world.cities.map(c=>[idAt(c.x,c.y),c]));
    if(reset){
      units.clear();impacts.length=0;
      const start=world.cities.find(c=>c.capital&&!players.get(c.owner)?.minor)||world.units[0];
      focus(start?.x??Math.floor(world.width/2),start?.y??Math.floor(world.height/2),true);
    }
    const alive=new Set(),nextOccupied=new Set();
    aircraft.clear();
    for(const u of world.units) {
      const tile=idAt(u.x,u.y);
      // A docked carrier and the city have distinct air groups, even on the same tile.
      if(u.air&&(u.carrier||cities.has(tile))){
        const base=u.carrier??tile;
        if(!aircraft.has(base))aircraft.set(base,[]);
        aircraft.get(base).push(u);
        continue;
      }
      const key=unitKey(u);
      alive.add(key);nextOccupied.add(tile);
      const prev=units.get(key);
      if(prev&&prev.data.x===u.x&&prev.data.y===u.y){prev.data=u;continue}
      const end=pos(u.x,u.y),unit={end,data:u};
      if(prev) {
        const a=unitPosition(prev,now);
        const from=nearby(a.u,end.u);
        // Teleports should not appear to march across the entire continent.
        if(Math.hypot(end.u-from,end.v-a.v)<3.5)unit.move={time:now,u:from,v:a.v};
      }
      units.set(key,unit);
    }
    for(const k of units.keys())if(!alive.has(k))units.delete(k);
    if(!dirty&&!changed){
      for(const index of nextOccupied)if(!occupied.has(index)){dirty=true;break}
      if(!dirty&&nextOccupied.size!==occupied.size)dirty=true;
    }
    occupied=nextOccupied;
    for(const hit of world.hits||[])if(hit.amount>0)impacts.push({...hit,start:now});
    if(hover)inspect(world.plots[hover.i]);
    request(changed);
  }
  function constrain(){
    if(!world.wrapX)camera.u=clamp(0,camera.u,world.width-.5);
    camera.v=clamp(-(world.height-1)*step,camera.v,0);
  }
  function setScale(){scale=clamp(66,Math.min(width/17.4,height/9.4),180)*zoomLevel}
  function resize(){
    if(!canvas.clientWidth||!canvas.clientHeight)return;
    width=canvas.clientWidth;height=canvas.clientHeight;
    dpr=Math.min(2,window.devicePixelRatio||1);
    for(const el of [canvas,ground]){
      el.width=Math.round(width*dpr);el.height=Math.round(height*dpr);
      el.getContext("2d").setTransform(dpr,0,0,dpr,0,0);
    }
    mini.width=Math.round(mini.clientWidth*dpr);mini.height=Math.round(mini.clientHeight*dpr);
    miniDirty=true;
    setScale();request(true);
  }
  function manual(){
    api.manual();
    travel=null;inspect(null);
  }
  function zoom(multiplier,x=width/2,y=height/2){
    manual();
    const a=unproject(x,y);
    zoomLevel=clamp(.38,zoomLevel*multiplier,2.65);setScale();
    const b=unproject(x,y);camera.u+=a.u-b.u;camera.v+=a.v-b.v;
    if(world)constrain();
    request(true);
  }
  function pan(dx,dy){
    if(!world)return;
    manual();camera.u+=dx;camera.v+=dy*step;constrain();request(true);
  }
  function listen(el,event,fn) {el.addEventListener(event,fn,{signal:wait.signal,passive:false})}
  function pointer(e){
    const r=canvas.getBoundingClientRect();
    return [(e.clientX-r.left)*width/r.width,(e.clientY-r.top)*height/r.height];
  }
  const snapshotLabel=turn=>api.zh?"第 "+turn+" 回合自动存档":"Turn "+turn+" autosave";
  function changeLabel(f){
    const n=f.pressureChange;
    if(n==null)return "";
    return (api.zh?"上回合压力变化 ":"Last pressure change ")+(n>0?"+":"")+n;
  }
  function religionTip(c){
    const faiths=c.religions.slice().sort((a,b)=>(b.id===c.majority)-(a.id===c.majority));
    const name=f=>f.name||api.name("religion",f.id);
    function row(f,label,heading=false){
      const line=document.createElement("div");
      const icon=document.createElement("img");
      icon.src=api.art("religion",f.id);
      icon.alt=name(f);
      if(heading)line.className="cx-holy";
      line.append(icon,label);
      tip.append(line);
    }
    tip.replaceChildren();
    for(const f of faiths)if(f.holy){
      row(f,api.zh?name(f)+"的圣城":"Holy city of "+name(f),true);
    }
    for(const f of faiths){
      if(!f.followers&&!f.pressure)continue;
      const majority=f.id===c.majority;
      const prefix=majority&&!f.holy?name(f)+" · ":"";
      const count=f.followers+(api.zh?" 追随者":f.followers===1?" follower":" followers");
      const pressure=f.pressure>0?(api.zh?"（+"+f.pressure+" 压力）":" (+"+f.pressure+" pressure)"):"";
      const change=changeLabel(f);
      row(f,prefix+count+pressure+(change?" · "+change:""));
      if(majority)for(const id of f.beliefs){
        const belief=document.createElement("div");
        belief.className="cx-belief";
        belief.textContent=api.name("belief",id);
        tip.append(belief);
      }
    }
    if(c.religionTurn!=null){
      const note=document.createElement("small");
      note.textContent=snapshotLabel(c.religionTurn);
      tip.append(note);
    }
  }
  function inspectAt(x,y){
    const hit=banners.find(b=>x>=b.left&&x<=b.right&&Math.abs(y-b.y)<=b.h*.52);
    const religion=!!hit?.faith&&Math.abs(x-hit.symbolX)<hit.faith/2;
    inspect(hit?world.plots[hit.i]:tileAt(x,y),x,y,religion,hit?.base);
  }
  const unitLine=u=>api.name("unit",u.type)+" · "+u.hp+"/"+u.maxHp;
  function airLabel(base){
    const label=typeof base==="number"?(api.zh?"驻城飞机":"City aircraft"):(api.zh?"舰载机":"Carrier aircraft");
    return label+" · "+aircraft.get(base).length;
  }
  let hoverReligion=false,hoverBase;
  function inspect(p,x,y,religion=hoverReligion,base){
    if(!p){if(hover)request();hover=null;tip.hidden=true;return}
    if(x!==undefined){
      tip.style.left=x+"px";tip.style.top=y+"px";
      tip.style.transform="translate("+(x>width/2?"calc(-100% - 14px)":"14px")+","+
        (y>height/2?"calc(-100% - 14px)":"14px")+")";
    }
    const c=cities.get(p.i);
    religion=!!(religion&&c?.majority>=0&&c.religions?.length);
    if(x===undefined){
      const first=aircraft.get(hoverBase)?.[0];
      if(first&&idAt(first.x,first.y)===p.i)base=hoverBase;
    }
    if(p===hover&&x!==undefined&&religion===hoverReligion&&base===hoverBase)return;
    hover=p;hoverReligion=religion;hoverBase=base;request();tip.hidden=false;
    tip.classList.toggle("cx-religion-tip",religion);
    if(religion){religionTip(c);return}
    const title=[];
    if(p.hidden){tip.textContent=api.zh?"未探索":"Unexplored";return}
    if(aircraft.has(base)){
      tip.textContent=[airLabel(base),...aircraft.get(base).map(unitLine)].join("\n");
      return;
    }
    if(c){
      title.push(c.name+(c.hp==null?"":" · "+c.hp+"/"+c.maxHp));
      if(aircraft.has(p.i))title.push(airLabel(p.i));
      if(c.foodNeeded>0){
        const turns=c.growthTurns>0?(api.zh?" · "+c.growthTurns+" 回合后增长":" · Growth in "+c.growthTurns+" turns"):"";
        title.push((api.zh?"存粮  ":"Stored food  ")+c.foodStored+"/"+c.foodNeeded+turns);
      }
      if(c.item>=0){
        const bonus=c.productionBonus||0;
        const amount=c.progress+(bonus?" + "+bonus:"");
        const pct=c.cost>0?" · "+amount+"/"+c.cost+" ("+Math.min(100,Math.floor(100*(c.progress+bonus)/c.cost))+"%)":"";
        title.push((api.zh?"生产  ":"Production  ")+api.name(c.kind,c.item)+pct+
          (c.reported?(api.zh?"（回合快照）":" (turn report)"):""));
      }else if(c.kind==="idle")title.push(api.zh?"未选择生产项目":"No production selected");
      if(c.kind==="pending")title.push(api.zh?"预计已完工，等待新生产项目":"Likely complete, awaiting the next order");
      else if(c.estimated)title.push(api.zh?"生产进度按本回合结算和换产记录估算":"Estimated from turn production and orders");
      if(c.savedProgress?.foodNeeded)title.push(api.zh?"增长和生产回合按自动存档估算":"Growth and production turns estimated from autosave");
      if(c.religionTurn!=null)title.push((api.zh?"宗教 · ":"Religion · ")+snapshotLabel(c.religionTurn));
      for(const f of (c.religions||[]).slice().sort((a,b)=>(b.id===c.majority)-(a.id===c.majority))){
        const name=f.name||api.name("religion",f.id);
        const pressure=f.pressure==null?changeLabel(f):(api.zh?"压力 +":"pressure +")+f.pressure+(api.zh?"/回合":"/turn");
        title.push((f.id===c.majority?"◆ ":"")+name+" · "+f.followers+(api.zh?" 人":" followers")+
          (pressure?" · "+pressure:""));
        if(f.beliefs.length)title.push((api.zh?"信条  ":"Beliefs  ")+f.beliefs.map(id=>api.name("belief",id)).join(" · "));
      }
    }
    if(p.feature>=0)title.push(api.name("feature",p.feature));
    for(const {data:u} of units.values())if(idAt(u.x,u.y)===p.i){
      title.push(unitLine(u));
      const key=unitKey(u);
      if(aircraft.has(key))title.push(airLabel(key));
    }
    if(p.resource>=0&&resources)title.push(api.name("resource",p.resource));
    if(p.improvement>=0)title.push(api.name("improvement",p.improvement));
    title.push(api.name("terrain",p.terrain)+(p.fog?(api.zh?"（不在视野内）":" (out of sight)"):""));
    if(p.yields)title.push(p.yields.map((n,i)=>n>0?labels[i]+" "+n:"").filter(Boolean).join(" · "));
    const content=title.filter(Boolean).join("\n");
    if(tip.textContent!==content)tip.textContent=content;
  }
  canvas.style.touchAction=mini.style.touchAction="none";
  canvas.style.cursor="grab";mini.style.cursor="crosshair";
  listen(canvas,"wheel",e=>{
    e.preventDefault();
    const delta=e.deltaY*(e.deltaMode===1?18:1);
    zoom(Math.exp(clamp(-.38,-delta*.00135,.38)),...pointer(e));
  });
  // Two fingers zoom around their midpoint. A tap shows what is under it.
  const fingers=new Map();
  let pinch=null,tapped=null;
  function spread(){
    const [a,b]=[...fingers.values()];
    return {size:Math.max(20,Math.hypot(a[0]-b[0],a[1]-b[1])),x:(a[0]+b[0])/2,y:(a[1]+b[1])/2};
  }
  listen(canvas,"pointerdown",e=>{
    if(!world||e.button!==0)return;
    e.preventDefault();canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId,pointer(e));
    manual();
    if(fingers.size===2){pinch=spread();drag=tapped=null;return}
    if(fingers.size>2)return;
    tapped=e.pointerType==="mouse"?null:pointer(e);
    drag=unproject(...pointer(e));canvas.style.cursor="grabbing";request();
  });
  listen(canvas,"pointermove",e=>{
    if(!world)return;
    if(fingers.has(e.pointerId)){
      const at=pointer(e);
      fingers.set(e.pointerId,at);
      if(tapped&&Math.hypot(at[0]-tapped[0],at[1]-tapped[1])>8)tapped=null;
    }
    if(pinch){
      if(fingers.size!==2)return;
      const next=spread(),under=unproject(pinch.x,pinch.y);
      zoom(next.size/pinch.size,pinch.x,pinch.y);
      const b=unproject(next.x,next.y);
      camera.u+=under.u-b.u;camera.v+=under.v-b.v;
      pinch=next;constrain();request(true);return;
    }
    if(!drag){inspectAt(...pointer(e));return}
    const b=unproject(...pointer(e));
    camera.u+=drag.u-b.u;camera.v+=drag.v-b.v;
    constrain();request(true);
  });
  listen(canvas,"lostpointercapture",e=>{
    fingers.delete(e.pointerId);
    // The finger left after a pinch must not make the map jump.
    if(pinch){if(!fingers.size)pinch=null;return}
    drag=null;canvas.style.cursor="grab";
    if(tapped)inspectAt(...tapped);
    tapped=null;
  });
  listen(canvas,"pointerleave",e=>{if(e.pointerType==="mouse")inspect(null)});
  function find(e) {
    if(!world)return;
    const rect=mini.getBoundingClientRect();
    const y=clamp(0,world.height-1-Math.floor((e.clientY-rect.top)/rect.height*world.height),world.height-1);
    const x=clamp(0,Math.floor((e.clientX-rect.left)/rect.width*(world.width+.5)-(y&1)*.5),world.width-1);
    focus(x,y,true);
  }
  listen(mini,"pointerdown",e=>{e.preventDefault();mini.setPointerCapture(e.pointerId);manual();find(e)});
  listen(mini,"pointermove",e=>{if(mini.hasPointerCapture(e.pointerId))find(e)});
  const observer=new ResizeObserver(resize);
  observer.observe(canvas);observer.observe(mini);resize();
  return {
    update,focus,resize,zoom,pan,
    toggleResources(){resources=!resources;if(hover)inspect(hover);request(true);return resources},
    toggleYields(){showYields=!showYields;request(true);return showYields},
    destroy(){
      disposed=true;observer.disconnect();wait.abort();cancelAnimationFrame(raf);
      tip.remove();units.clear();aircraft.clear();images.clear();atlas.clear();flags.clear();gpu?.destroy();gpu=null;
    }
  };
};
