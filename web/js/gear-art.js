"use strict";
(() => {
  const finishes = {
    maggie:["bd6476","e4c68a","62332d"], jakobs:["a96239","d3a662","673426"],
    maliwan:["446ca6","ff8537","e1dbce"], hyperion:["efb42d","f1ebe0","435262"],
    torgue:["d5482b","f9ba3a","55576b"], vladof:["ad3627","dfab64","805342"],
    dahl:["637653","cdb782","454639"], tediore:["65808c","bcd3d3","395064"],
    bandit:["c03527","ecc15c","614538"], scav:["93b545","db622a","445446"],
    laser:["36a2c4","a1feff","54567c"], atlas:["cfcbc5","bd3729","464352"],
    cov:["bb4d29","ecb455","4a7166"], order:["ded2b8","ef7356","423859"],
    ripper:["bc3528","eeac45","73534a"], daedalus:["708496","d6ebed","364854"],
    bl1:["a58250","cfaa71","67442f"], tps:["488cac","9de9eb","465469"],
    ttwl:["8055ab","f8c260","553449"], aodk:["794e99","eab855","553449"],
    default:["5d8192","edae47","414255"]
  };
  function palette(description,game) {
    const key=Object.keys(finishes).find(k=>description.toLowerCase().includes(k));
    return [...(finishes[key]||finishes[game]||finishes.default),"39404c","a4afb4"].map(s=>"#"+s);
  }
  // Decode the game's BC1 blocks once per texture. UVs stay attached to the mesh during rotation.
  function decode(map) {
    if(!map) return null;
    const {width:w,height:h}=map, raw=atob(map.blocks), data=new Uint8Array(w*h*3);
    const colors=new Uint8Array(12);
    for(let i=0;i<raw.length;i+=8) {
      for(let j=0;j<2;j++){
        const v=raw.charCodeAt(i+j*2)+256*raw.charCodeAt(i+j*2+1);
        colors[3*j]=(v>>11)*255/31; colors[3*j+1]=((v>>5)&63)*255/63; colors[3*j+2]=(v&31)*255/31;
      }
      const three=raw.charCodeAt(i)+256*raw.charCodeAt(i+1)<=raw.charCodeAt(i+2)+256*raw.charCodeAt(i+3);
      for(let j=0;j<3;j++){
        const a=colors[j],b=colors[3+j];
        colors[6+j]=three?(a+b)/2:(2*a+b)/3;
        colors[9+j]=three?0:(a+2*b)/3;
      }
      const x=(i/2)%w,y=Math.floor(i/(2*w))*4;
      for(let row=0;row<4;row++){
        let bits=raw.charCodeAt(i+4+row);
        for(let col=0;col<4;col++,bits>>=2){
          const dst=((y+row)*w+x+col)*3,src=(bits&3)*3;
          data[dst]=colors[src];data[dst+1]=colors[src+1];data[dst+2]=colors[src+2];
        }
      }
    }
    return {data,w,h,diffuse:map.diffuse};
  }
  function render(ctx,triangles,size,cx,cy,tex,parts,game,focus){
    const {width:w,height:h}=ctx.canvas, image=ctx.createImageData(w,h), pixels=image.data;
    const zbuf=new Float32Array(w*h).fill(-Infinity), normals=new Float32Array(w*h);
    const maker=String(parts.Maker||parts.Manufacturer||"").toLowerCase();
    const finish=/maggie/i.test(String(parts.Balance||parts.Title))?"maggie":
      Object.keys(finishes).some(k=>maker.includes(k))?maker:Object.values(parts).join(" ");
    const paints=palette(finish,game).map(hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)));
    const rarityColors={common:[205,216,226],uncommon:[99,224,142],rare:[85,161,255],epic:[185,114,255],legendary:[255,163,67],pearlescent:[67,232,220],seraph:[255,125,188],black:[65,49,83]};
    const rarity=rarityColors[String(parts.Rarity||"").toLowerCase()];
    const element=String(parts.Element||"");
    const energy=/shock|electric/i.test(element)?[77,194,255]:/fire|incendiary/i.test(element)?[255,95,32]:
      /acid|corros/i.test(element)?[149,238,59]:/cryo|frost/i.test(element)?[111,240,255]:
      /slag/i.test(element)?[198,93,255]:/radiation/i.test(element)?[246,230,64]:null;
    const accent=(!tex&&rarity)||energy||paints[1];
    const sample=new Float32Array(3);
    function sampleTexture(u,v){
      const x=u*tex.w-.5,y=v*tex.h-.5,ix=Math.floor(x),iy=Math.floor(y);
      const sx=x-ix, sy=y-iy;
      const x0=ix&(tex.w-1),x1=(ix+1)&(tex.w-1),y0=(iy&(tex.h-1))*tex.w,y1=((iy+1)&(tex.h-1))*tex.w;
      const data=tex.data;
      for(let i=0;i<3;i++){
        const a=data[3*(x0+y0)+i]*(1-sx)+data[3*(x1+y0)+i]*sx;
        const b=data[3*(x0+y1)+i]*(1-sx)+data[3*(x1+y1)+i]*sx;
        sample[i]=a*(1-sy)+b*sy;
      }
    }
    for(const [a,b,c,slot] of triangles){
      const x=(a[0]-cx)*size+w/2,y=(a[1]-cy)*size+h/2;
      const dx=(b[0]-a[0])*size,dy=(b[1]-a[1])*size,dz=(b[2]-a[2])*size;
      const ex=(c[0]-a[0])*size,ey=(c[1]-a[1])*size,ez=(c[2]-a[2])*size;
      const nx=dy*ez-dz*ey,ny=dz*ex-dx*ez,nz=dx*ey-dy*ex;
      if(Math.abs(nz)<.01) continue;
      const norm=Math.sign(nz)/Math.hypot(nx,ny,nz);
      const sun=(.35*nx-.76*ny+.56*nz)*norm, facing=nz*norm;
      const sky=Math.max(0,-ny*norm);
      const light=.61+Math.max(0,sun)*.47+.14*sky+(sun>.54?.09:0);
      const steel=/steel|trim|barrel|sight/i.test(slot);
      const shine=4+(steel?67:32)*Math.pow(Math.max(0,(.18*nx-.44*ny+.875*nz)*norm),22)+30*(1-facing)**3;
      const rim=Math.max(0,(-.64*nx+.65*ny+.38*nz)*norm)**3;
      const glow=slot==="Lens" || slot==="Element";
      const base=slot===focus?[252,63,133]:/grip|stock/i.test(slot)?paints[2]:/sight|mag/i.test(slot)?paints[3]:paints[0];
      const xmin=Math.max(0,Math.ceil(x+Math.min(0,dx,ex))), xmax=Math.min(w-1,x+Math.max(0,dx,ex));
      const ymin=Math.max(0,Math.ceil(y+Math.min(0,dy,ey))), ymax=Math.min(h-1,y+Math.max(0,dy,ey));
      for(let j=ymin;j<=ymax;j++)for(let i=xmin;i<=xmax;i++){
        const s=((i-x)*ey-(j-y)*ex)/nz,t=((j-y)*dx-(i-x)*dy)/nz;
        if(s<0||t<0||s+t>1)continue;
        const k=j*w+i,z=a[2]*size+s*dz+t*ez;
        if(z<=zbuf[k])continue;
        zbuf[k]=z;normals[k]=sun;
        const u=a[3]+s*(b[3]-a[3])+t*(c[3]-a[3]),v=a[4]+s*(b[4]-a[4])+t*(c[4]-a[4]);
        if(tex)sampleTexture(u,v);
        const grain=tex?0:Math.sin(Math.floor(u*150)*31+Math.floor(v*150)*17);
        const mask=tex?sample[1]/255:slot==="Trim"?.95:slot==="Steel"?.08:.5;
        const wear=tex?sample[2]/255:Math.max(0,grain*.08);
        const tint=slot===focus?base:slot==="Muzzle"?[9,13,19]:glow?(energy||[62,207,232]):mask>.76?accent:mask<.12?paints[3]:base;
        for(let channel=0;channel<3;channel++){
          const weight=tex && slot!==focus && !tex.diffuse ? Math.min(1,Math.max(0,(mask-.6)*3.4)) : 0;
          const paint=tex && mask>=.12 && slot!==focus?base[channel]*(1-weight)+accent[channel]*weight:tint[channel];
          const pigment=tex?.diffuse && slot!==focus?sample[channel]:
            (paint*(1-.44*wear)+paints[4][channel]*.44*wear)*(.79+(tex?sample[0]/255:.65)*.57);
          pixels[4*k+channel]=slot==="Muzzle"?pigment*.7:glow?tint[channel]*1.12:
              pigment*light+shine+rim*(channel===2?44:channel===1?26:11);
        }
        pixels[4*k+3]=255;
      }
    }
    for(let k=w+1;k<zbuf.length-w-1;k++){
      const z=zbuf[k];
      if(z===-Infinity)continue;
      const edge=z-Math.min(zbuf[k-1],zbuf[k+1],zbuf[k-w],zbuf[k+w]);
      if(edge>5 || Math.abs(normals[k]-normals[k-1])>.67 || Math.abs(normals[k]-normals[k-w])>.67){
        for(let channel=0;channel<3;channel++)pixels[k*4+channel]=Math.round(pixels[k*4+channel]*(tex?.4:.62));
      }
    }
    // Blend the silhouette without blurring markings inside the object.
    for(let k=w+1;k<zbuf.length-w-1;k++){
      if(zbuf[k]!==-Infinity)continue;
      const n=(zbuf[k-1]!==-Infinity)+(zbuf[k+1]!==-Infinity)+(zbuf[k-w]!==-Infinity)+(zbuf[k+w]!==-Infinity);
      if(!n)continue;
      const src=zbuf[k-1]!==-Infinity?k-1:zbuf[k+1]!==-Infinity?k+1:zbuf[k-w]!==-Infinity?k-w:k+w;
      for(let c=0;c<3;c++)pixels[k*4+c]=pixels[src*4+c];
      pixels[k*4+3]=n===1?39:104;
    }
    ctx.putImageData(image,0,0);
  }
  window.GearArt={palette,decode,render};
})();
