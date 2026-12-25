-- Lua 5.1. Test BNW's once-per-deal team hooks and publicly accepted flags.
local war,peace
GameEvents={
    DeclareWar={Add=function(fn) war=fn end},
    MakePeace={Add=function(fn) peace=fn end},
}
local turn,active,reads=30,0,0
Game={GetGameTurn=function() return turn end,GetActivePlayer=function() return active end}
GameDefines={MAX_MAJOR_CIVS=6}
YieldTypes={YIELD_FOOD=0}
GameInfo={Technologies={},Specialists={},UnitClasses={},Units={}}
Players,Teams={},{}
-- Player 3 is on player 0's team. Player 1 leads team zero. Observer=2.
for id,team in pairs({[0]=5,[1]=0,[2]=2,[3]=5,[4]=4,[6]=6}) do
    local p={alive=true,friend={},denounced={}}
    function p:IsAlive() return self.alive end
    function p:IsObserver() return id==2 end
    function p:GetTeam() return team end
    function p:IsDoF(other)
        reads=reads+1
        assert(Players[other]:GetTeam()~=team and other<6 and other~=2)
        return self.friend[other] or false
    end
    function p:IsDenouncedPlayer(other) return self.denounced[other] or false end
    Players[id]=p
    local t={pact={},research={}}
    function t:GetLeaderID()
        for i=0,6 do
            local player=Players[i]
            if player and player:IsAlive() and player:GetTeam()==team then return i end
        end
        return -1
    end
    function t:IsDefensivePact(other) return self.pact[other] or false end
    function t:IsHasResearchAgreement(other) return self.research[other] or false end
    Teams[team]=t
end
dofile("ui/CHMObserverData.lua")
dofile("ui/CHMObserverDiplomacy.lua")
local D=CHMObserverDiplomacy
local function nextEvent(kind,a,b)
    local e=assert(D.take(),"missing "..kind)
    assert(e.kind==kind and e.owner==a and e.target==b and e.turn==turn)
    local heading,text=D.describe(e,function(en) return en end,"A","B")
    assert(#heading>0 and text:sub(1,1)=="A" and text:sub(-1)=="B")
    heading,text=D.describe(e,function(_,zh) return zh end,"丹麥","朝鮮")
    assert(#heading>0 and text:find("丹麥")<text:find("朝鮮"))
    if kind=="war" then assert(text=="丹麥 向 朝鮮 宣戰") end
end
D.update(true)
war(5,0)
assert(reads==0 and not D.take())
active=2
Players[0].friend[1]=true
Players[1].friend[0]=true
Teams[5].pact[4]=true
D.update(true)
D.update(true)
assert(reads>0 and not D.take(),"no old agreements on hot join")
-- Two rapid transitions within one second, preserving the aggressor.
war(0,5)
peace(5,0)
war(6,0)
peace(6,5)
war(5,2)
nextEvent("war",1,0)
nextEvent("peace",0,1)
assert(not D.take(),"skip observer and automatic city-state changes")
Players[0].friend[1]=false
Players[1].friend[0]=false
Players[1].denounced[0]=true
D.update(true)
D.update(true)
nextEvent("denounce",1,0)
assert(not D.take())
Players[1].denounced[0]=false
D.update(true)
Players[0].friend[1]=true
Players[1].friend[0]=true
Teams[5].pact[0],Teams[0].pact[5]=true,true
Teams[5].research[0],Teams[0].research[5]=true,true
D.update(true)
nextEvent("friendship",0,1)
nextEvent("pact",0,1)
nextEvent("research",0,1)
assert(not D.take(),"team deals are one notice, not one per player pair")
Players[0].alive=false
D.update(true)
assert(not D.take(),"no repeated agreement after leader changes")
war(5,0)
nextEvent("war",3,1)
war(0,5)
D.update(false)
peace(5,0)
Players[1].denounced[3]=true
D.update(true)
assert(not D.take(),"no replay after leaving clean view")
war(5,0)
turn=10
assert(not D.take())
D.update(true)
assert(not D.take(),"rewound turn resets old events")
war(5,0)
active=0
assert(not D.take())
D.update(true)
active=2
D.update(true)
assert(not D.take(),"no old events after changing seats")
print("Observer diplomacy hooks, agreements, localization and seat lifecycle passed")
