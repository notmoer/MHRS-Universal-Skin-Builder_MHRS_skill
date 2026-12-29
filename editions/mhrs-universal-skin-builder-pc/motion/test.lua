local api=dofile('Claude279Motion.lua');local poses=dofile('poses.lua');local cfg=api.config
local function simulate(p,frames,vel,s)
 local d,h
 for i=1,frames do
  local moving={};for name,v in pairs(p) do moving[name]={x=v.x,y=v.y,z=v.z+vel*i/60} end
  s,d,h=api.advance(s or {},moving,1/60,cfg)
 end
 local hairs,skirts=0,0
 for _,q in ipairs(api.samples) do
  local len=api.len(d[q.name]);if q.kind=='hair' then hairs=math.max(hairs,len) else skirts=math.max(skirts,len) end
 end
 assert(hairs<=.024001 and skirts<=.062001);return s,d,h,hairs,skirts
end
local output={}
for name,p in pairs(poses) do
 local s,d,h,wind,push=simulate(p,40,0);assert(wind==0)
 if name=='run' then assert(push>0 and h>0) end
 local values={};for n,a in pairs(d) do values[#values+1]=string.format('"%s":[%.8f,%.8f,%.8f]',n,a.x,a.y,a.z) end
 output[#output+1]='"'..name..'":{'..table.concat(values,',')..'}'
end
local f=assert(io.open('offsets.json','w'));f:write('{'..table.concat(output,',')..'}');f:close()
local s,d,h,w,k=simulate(poses.run,60,4);print('run',h,w,k);assert(w>0 and k>0)
local stop={};for n,p in pairs(poses.run) do stop[n]={x=p.x,y=p.y,z=p.z+4} end
local _,_,_,r=simulate(stop,90,0,s);assert(r<.00001);print('stop',r)
cfg.hair=false;local _,_,_,a,b=simulate(poses.run,60,4);assert(a==0 and b>0)
cfg.hair=true;cfg.skirt=false;local _,_,_,a,b=simulate(poses.run,60,4);assert(a>0 and b==0)
print('isolated toggles OK')
