-- Claude / f_wst279 / cc10a36a1f. Standalone; never writes equipment, body joints or files.
local samples=__SAMPLES__
local ratios=__RATIOS__
local cfg={hair=true,skirt=true,wind=1.0,push=1.0,drape=1.0}
local hasHair=false
for _,sample in ipairs(samples) do if sample.kind=='hair' then hasHair=true end end
local abs,sqrt,sin,exp=math.abs,math.sqrt,math.sin,math.exp
local function v(x,y,z) return {x=x,y=y,z=z} end
local zero=v(0,0,0)
local function mul(a,t) return v(a.x*t,a.y*t,a.z*t) end
local function add(a,b) return v(a.x+b.x,a.y+b.y,a.z+b.z) end
local function sub(a,b) return v(a.x-b.x,a.y-b.y,a.z-b.z) end
local function dot(a,b) return a.x*b.x+a.y*b.y+a.z*b.z end
local function len(a) return sqrt(dot(a,a)) end
local function cross(a,b) return v(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x) end
local function unit(a) local n=len(a); assert(n>1e-6,'骨架轴异常'); return mul(a,1/n) end
local function cap(x,a,b) return math.max(a,math.min(x,b)) end
local function limit(a,b) local n=len(a); if n>b then return mul(a,b/n) end; return a end
local function blend(a,b,s) return add(a,mul(sub(b,a),s)) end
local function vec(p) assert(p and abs(p.x)<1e6 and abs(p.y)<1e6 and abs(p.z)<1e6,'坐标无效');return v(p.x,p.y,p.z) end
local function axis(p)
    local x=unit(sub(p.L_Leg_00,p.R_Leg_00))
    local z=unit(cross(x,sub(p.Spine_00,p.Waist_00)))
    return x,cross(z,x),z
end
local function capsule(u,w,r)
    local a=sub(w,u);local h=len(a);assert(h>.16 and h<.84,'腿长超出范围')
    return {u=u,a=a,inv=1/(h*h),r=h*r}
end
local function force(point,outward,c)
    local t=cap(dot(sub(point,c.u),c.a)*c.inv,0,1)
    local sep=sub(point,add(c.u,mul(c.a,t)))
    local dist=len(sep);local pen=c.r+.014-dist
    if pen<=0 then return zero,0 end
    -- Do not flip skirt normals inward if a fast step crosses a sample.
    local normal=dist>1e-5 and mul(sep,1/dist) or outward
    if dot(normal,outward)<.2 then normal=outward end
    return mul(unit(add(normal,outward)),pen),1
end
local function advance(state,p,dt,cfg)
    local origin=p.Waist_00;local x,y,z=axis(p)
    local travel=state.last and sub(origin,state.last) or zero
    if len(travel)>.6 or dt>.13 or dt<=0 then state={};travel=zero end
    dt=cap(dt,1/180,1/20);state.last=origin
    local function project(a) return add(add(mul(x,a.x),mul(y,a.y)),mul(z,a.z)) end
    local legs={}
    for _,side in ipairs({'L','R'}) do
        local n=side..'_Leg_0';local r=ratios[side]
        legs[#legs+1]=capsule(p[n..'0'],p[n..'1'],r[1]);legs[#legs+1]=capsule(p[n..'1'],p[n..'2'],r[2])
    end
    local liftL=dot(unit(legs[1].a),z);local liftR=dot(unit(legs[3].a),z)
    local lift=math.max(liftL,liftR)
    local lateral=cap((lift-.52)/.19,0,1)
    local dual=cap((math.min(liftL,liftR)-.15)/.55,0,1)
    local fold=cap((.45-math.min(-dot(unit(legs[1].a),y),-dot(unit(legs[3].a),y)))/.24,0,1)
    local vel=mul(travel,1/dt);vel=v(vel.x,0,vel.z)
    state.vel=blend(state.vel or zero,limit(vel,5),1-exp(-dt*8))
    local gust=cap((len(state.vel)-.07)/3.5,0,1)
    state.phase=(state.phase or 0)+dt*(3.1+gust*.95)
    local output,contacts,backHits={},0,0
    -- Relative knee travel also catches stationary turns and running in place.
    local speed=0
    for _,i in ipairs({1,3}) do
        if state[i] then speed=math.max(speed,len(sub(legs[i].a,state[i]))/dt) end
        state[i]=legs[i].a
    end
    state.stride=math.max(cap(speed/1.8,0,1),gust,(state.stride or 0)*exp(-dt*10))
    for _,q in ipairs(samples) do
        local goal=zero; local hair=q.kind=='hair'
        if hair and cfg.hair then
            local phase=state.phase-q.depth*.6+q.phase
            goal=add(mul(state.vel,-.0048),mul(x,gust*(.006*sin(phase)+.002*sin(phase*1.63))))
            goal=limit(mul(goal,q.depth*cfg.wind),.024)
        elseif not hair and cfg.skirt then
            local outward=unit(project(v(q.x,0,q.z)))
            local offset=sub(p[q.name],add(origin,project(q.rest)))
            local strongest,behind=zero,zero
            local rear=q.rear==1
            local shift=add(origin,limit(offset,.045))
            for _,a in ipairs(q.cloud) do
                local point=add(shift,project(a))
                for i,c in ipairs(legs) do
                    local f,hit=force(point,outward,c);contacts=contacts+hit
                    if dot(f,f)>dot(strongest,strongest) then strongest=f end
                    if rear and i%2==1 and hit>0 then
                        backHits=backHits+1
                        if dot(f,f)>dot(behind,behind) then behind=f end
                    end
                end
            end
            -- Additional inner surface samples for both thighs. Never use the
            -- front-panel fold suppression to switch off a trailing thigh.
            local moving=state.stride
            if moving>0 then
                for _,a in ipairs(q.thigh) do
                    local point=add(shift,project(a))
                    for i=1,3,2 do
                        local f,hit=force(point,outward,legs[i]);contacts=contacts+hit
                        if rear then backHits=backHits+hit end
                        f=mul(f,moving)
                        if dot(f,f)>dot(strongest,strongest) then strongest=f end
                        if rear and dot(f,f)>dot(behind,behind) then behind=f end
                    end
                end
            end
            goal=limit(mul(strongest,cfg.push*(.64+.48*q.depth)),.062)
            -- Raised knees slide underneath cloth. Avoid shoving the front panel into a folded leg.
            local side=mul(x,dot(goal,x)*(.65+.35*dual))
            goal=mul(blend(goal,side,lateral),1-fold)
            if rear and len(behind)>0 then
                local back=limit(mul(behind,cfg.push*(.64+.48*q.depth)),.062)
                goal=blend(goal,back,moving)
            end
            -- Gravity acts on excess world height only. Never sink a resting
            -- hem or stretch the root, even after a long pause or teleport.
            local raised=cap(offset.y-.001,0,.085)
            local fall=math.min(.044,raised*.78)*q.depth*cfg.drape
            goal=limit(v(goal.x,goal.y-math.max(0,goal.y)*moving-fall,goal.z),.062)
        end
        -- Two cascaded exponential filters, no free-running wind while stopped.
        local old=state[q.name] or {a=zero,b=zero}
        local k=1-exp(-dt*(hair and 13 or (len(goal)>len(old.b) and 46 or 17)))
        old.a=blend(old.a,goal,k);old.b=blend(old.b,old.a,k)
        if (hair and not cfg.hair) or (not hair and not cfg.skirt) then old.a=zero;old.b=zero end
        state[q.name]=old;output[q.name]=old.b
    end
    return state,output,contacts,backHits
end
if not re then return {advance=advance,samples=samples,config=cfg,len=len} end
local enabled,pending=false,{}
local message='关闭 · 穿上 Claude 公会十字后启用'
local state,owned={},{}
local previous,frame,identity=nil,0,nil
local function id(o) return tostring(sdk.to_ptr(o)) end
local function pos(j) return vec(j:call('get_Position')) end
local function localpos(j) return vec(j:call('get_LocalPosition')) end
local function send(j,method,p) j:call(method,Vector3f.new(p.x,p.y,p.z)) end
local function master()
    local pm=sdk.get_managed_singleton('snow.player.PlayerManager');if not pm then return end
    local player=pm:call('findMasterPlayer()');if not player then return end
    local obj=player:call('get_GameObject');if not obj then return end
    local tr=obj:call('get_Transform');if not tr then return end
    return tr,id(tr)..':'..tostring(player:call('getPlayerIndex'))
end
local function armor(tr)
    local child=tr:call('get_Child')
    for _=1,100 do
        if not child then break end
        local obj=child:call('get_GameObject')
        local name=obj and obj:call('get_Name') or ''
        if name:lower():match('f_wst279%f[^%d]') then return id(child) end
        child=child:call('get_Next')
    end
end
local required={Head_00=true,Spine_00=true,Waist_00=true}
for _,side in ipairs({'L','R'}) do for i=0,2 do required[side..'_Leg_0'..i]=true end end
for _,q in ipairs(samples) do required[q.name]=true end
local function collect(tr)
    local joints={}
    for _,j in pairs(tr:get_Joints()) do
        local n=j:get_Name();if required[n] then assert(not joints[n],'同名骨骼 '..n);joints[n]=j end
    end
    return joints
end
local function restore()
    if #owned==0 then return end
    local tr,key=master();if not tr or key~=identity then owned={};return end
    local j=collect(tr)
    for i=#owned,1,-1 do
        local a=owned[i];local joint=j[a.name]
        if joint and id(joint)==a.id and len(sub(localpos(joint),a.written))<.000005 then
            send(joint,'set_LocalPosition',a.base)
            assert(len(sub(localpos(joint),a.base))<.00005,'还原未通过 '..a.name)
        end
        owned[i]=nil
    end
end
local function stop(msg)
    enabled=false;pending={};state={};previous=nil;message=msg
    local ok=pcall(restore);if not ok then message=msg..' · 还原失败，请重载场景';owned={} end
end
local function tick()
    restore()
    if pending.switch then enabled=not enabled;state={};identity=nil;previous=nil;message='关闭' end
    for _,k in ipairs({'hair','skirt'}) do if pending[k] then cfg[k]=not cfg[k] end end
    if pending.wind then cfg.wind=pending.wind end;if pending.push then cfg.push=pending.push end
    if pending.drape then cfg.drape=pending.drape end
    pending={};if not enabled then return end
    local tr,key=master();if not tr then return stop('玩家不可用，已关闭') end
    local lobby=sdk.get_managed_singleton('snow.LobbyManager');if lobby and lobby:call('isOnline') then return stop('联机已关闭') end
    local slot=armor(tr);if not slot then return stop('未识别 f_wst279，已关闭') end
    if identity and (identity~=key or state.slot~=slot) then return stop('角色或装备已切换') end
    identity=key
    local joints=collect(tr);local p={}
    for name in pairs(required) do assert(joints[name],'缺少 '..name);p[name]=pos(joints[name]) end
    local now=os.clock();local dt=previous and now-previous or 1/60;previous=now
    local offsets,hits,back;state,offsets,hits,back=advance(state,p,dt,cfg);state.slot=slot
    for _,q in ipairs(samples) do
        local name=q.name;local j=joints[name];local delta=offsets[name]
        local target=add(p[name],delta);local diff=len(sub(pos(j),target))
        if diff>.000025 and (q.kind=='hair' and cfg.hair or q.kind=='skirt' and cfg.skirt) then
            assert(diff<.15,'关节位移异常')
            local record={name=name,id=id(j),base=localpos(j)}
            send(j,'set_Position',target);record.written=localpos(j);owned[#owned+1]=record
            assert(len(sub(pos(j),target))<.001,'写入无效 '..name)
        end
    end
    frame=frame+1;message=string.format('帧 %d | 接触 %d | 后裙大腿 %d | 写入 %d',frame,hits,back,#owned)
end
local function guard(fn)
    local ok,why=pcall(fn);if not ok then stop('已停用：'..tostring(why)) end
end
re.on_pre_application_entry('UpdateBehavior',function() guard(restore) end)
re.on_pre_application_entry('PrepareRendering',function() guard(tick) end)
re.on_script_reset(function() guard(restore) end)
re.on_draw_ui(function()
    if not imgui.tree_node('Claude 279 · 裙摆物理 rc.2') then return end
    imgui.text(message)
    if imgui.button(enabled and '关闭动态补偿' or '启用动态补偿') then pending.switch=true end
    local changed,value
    if hasHair then
        if imgui.button(cfg.hair and '发梢微风：开' or '发梢微风：关') then pending.hair=true end
        changed,value=imgui.slider_float('微风强度',cfg.wind,0,1.5);if changed then pending.wind=value end
    end
    if imgui.button(cfg.skirt and '腿部推裙：开' or '腿部推裙：关') then pending.skirt=true end
    changed,value=imgui.slider_float('推裙强度',cfg.push,0,1.5);if changed then pending.push=value end
    changed,value=imgui.slider_float('自然下垂',cfg.drape,0,1.5);if changed then pending.drape=value end
    imgui.tree_pop()
end)
