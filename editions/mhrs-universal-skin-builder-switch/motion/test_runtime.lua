-- Host-independent exercise of the registration, write, restore and scope checks.
local hooks,joints,snap={}, {},dofile('poses.lua').run
local click,online,slot,report=nil,false,'f_wst279',''
local function copy(t) return {x=t.x,y=t.y,z=t.z} end
local function same(a,b) return a.x==b.x and a.y==b.y and a.z==b.z end
for n,p in pairs(snap) do
 local object={p=copy(p)}
 function object:get_Name() return n end
 function object:call(method,target)
  if method=='get_Position' or method=='get_LocalPosition' then return copy(self.p) end
  assert(n:match('^MhBone_') and (method=='set_Position' or method=='set_LocalPosition'))
  self.p=copy(target)
 end
 joints[n]=object
end
local function changed()
 local total=0;for n,j in pairs(joints) do if not same(j.p,snap[n]) then total=total+1 end end;return total
end
local child={call=function(self,k) if k=='get_GameObject' then return self elseif k=='get_Name' then return slot end end}
local tr={get_Joints=function()return joints end,call=function(_,k) if k=='get_Child' then return child end end}
local player={call=function(self,k) if k=='get_Transform' then return tr elseif k=='getPlayerIndex' then return 1 else return self end end}
sdk={to_ptr=tostring,get_managed_singleton=function(n) if n=='snow.LobbyManager' then return {call=function() return online end} end return player end}
Vector3f={new=function(x,y,z)return {x=x,y=y,z=z} end}
re={on_pre_application_entry=function(k,f)hooks[k]=f end,on_script_reset=function(f)hooks.reset=f end,on_draw_ui=function(f)hooks.ui=f end}
imgui={tree_node=function()return true end,tree_pop=function()end,text=function(msg)report=msg end,button=function(n)return click==n end,slider_float=function(_,v)return false,v end}
local clock=0;os.clock=function() clock=clock+1/60;return clock end
dofile('Claude279Motion.lua')
local function press(n) click=n;hooks.ui();click=nil end
local function frame() hooks.UpdateBehavior();hooks.PrepareRendering();hooks.ui() end
frame();assert(changed()==0);press('启用动态补偿');assert(changed()==0);frame();assert(changed()>0,report)
for i=1,120 do hooks.UpdateBehavior();assert(changed()==0);hooks.PrepareRendering();assert(changed()>0) end
local first
for n,j in pairs(joints) do if not same(j.p,snap[n]) then first=n;break end end
joints[first].p.x=99;hooks.UpdateBehavior();assert(joints[first].p.x==99);joints[first].p=copy(snap[first]);frame()
online=true;frame();assert(changed()==0 and report:find('联机'),report);online=false;frame();assert(changed()==0)
press('启用动态补偿');frame();assert(changed()>0);slot='f_wst2799';frame();assert(changed()==0 and report:find('未识别'),report)
slot='f_wst279';press('启用动态补偿');frame();assert(changed()>0);press('关闭动态补偿');frame();assert(changed()==0)
press('启用动态补偿');frame();assert(changed()>0);hooks.reset();assert(changed()==0)
print('PASS mock: default OFF, UI queue, 120 restores, external edits, online, wrong slot, OFF, reset')
