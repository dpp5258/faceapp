// Upright animal clinicians share the island's faceted storybook modeling style.
const staff=[];
const coat=mat('#fff6de'),uniform=mat('#91b9ae'),badgeRed=mat('#d6a5a0'),ink=mat('#4c5d62');
function makeClinician(kind,name,x,z){
  const g=new T.Group();g.position.set(x,.12,z);room.add(g);
  const fur=mat(kind==='dog'?'#c89560':kind==='rabbit'?'#f4eee0':'#b8a087');
  ry(0,.65,0,.22,.29,.66,coat,9,g);rb(0,.69,.22,.14,.5,.06,uniform,g);
  for(const xx of [-.08,.08]){const lapel=rb(xx,.91,.23,.09,.19,.035,coat,g);lapel.rotation.z=xx>0?.3:-.3}
  rb(-.15,.72,.24,.1,.13,.025,uniform,g);rb(-.15,.73,.26,.025,.08,.012,coat,g);rb(-.15,.73,.26,.08,.025,.012,coat,g);
  const legs=[],arms=[];
  for(const xx of [-.13,.13]){const leg=new T.Group();leg.position.set(xx,.38,0);g.add(leg);rb(0,-.12,0,.1,.25,.12,uniform,leg);rb(0,-.25,.04,.14,.09,.22,deepTeal,leg);legs.push(leg)}
  for(const xx of [-.31,.31]){const arm=new T.Group();arm.position.set(xx,.86,0);g.add(arm);rb(0,-.13,0,.13,.3,.16,coat,arm);rm(new T.IcosahedronGeometry(.075,1),fur,0,-.31,0,arm);arms.push(arm)}
  const head=rm(new T.IcosahedronGeometry(.29,1),fur,0,1.22,0,g);head.scale.set(1,1.05,.9);
  if(kind==='rabbit')for(const xx of [-.12,.12]){const ear=rm(new T.IcosahedronGeometry(.075,1),fur,xx,1.61,-.02,g);ear.scale.set(.85,2.7,.65);const inner=rm(new T.IcosahedronGeometry(.046,0),badgeRed,xx,1.61,.03,g);inner.scale.set(.7,2.3,.25)};
  if(kind==='dog'){for(const xx of [-.19,.19]){const ear=rm(new T.ConeGeometry(.12,.25,3),fur,xx,1.49,-.04,g);ear.rotation.z=xx>0?-.2:.2}rb(0,1.12,.26,.29,.16,.17,coat,g);rm(new T.IcosahedronGeometry(.045,1),ink,0,1.17,.36,g)}
  if(kind==='cat')for(const xx of [-.19,.19])rm(new T.ConeGeometry(.12,.22,3),fur,xx,1.49,-.02,g);
  for(const xx of [-.11,.11]){rm(new T.SphereGeometry(.027,7,5),ink,xx,1.27,.256,g);rm(new T.IcosahedronGeometry(.045,0),mat('#e8a095'),xx*1.6,1.16,.22,g)}
  if(kind==='dog'){
    for(const xx of [-.11,.11])rm(new T.TorusGeometry(.074,.012,5,16),ink,xx,1.27,.27,g);rb(0,1.28,.27,.08,.018,.02,ink,g);
    const stethoscope=rm(new T.TorusGeometry(.13,.018,5,20,Math.PI*1.65),ink,0,.86,.27,g);stethoscope.rotation.z=.55;
    rm(new T.CylinderGeometry(.045,.045,.02,10),uniform,.11,.73,.28,g).rotation.x=Math.PI/2;
  }else{
    rb(0,1.49,.07,.45,.12,.3,coat,g);rb(0,1.5,.23,.035,.085,.02,badgeRed,g);rb(0,1.5,.23,.085,.035,.02,badgeRed,g);
    rb(.32,.68,.15,.23,.32,.045,woodLight,g);rb(.32,.68,.18,.18,.25,.015,coat,g);for(let n=0;n<3;n++)rb(.32,.74-n*.06,.195,.11,.012,.01,uniform,g);
  }
  const tag=signBoard(name,1.1,.25,kind==='dog'?'#7f9c96':'#bd9690');tag.position.set(x,2.1,z);room.add(tag);
  const actor={g,x,z,legs,arms,tag,kind};staff.push(actor);return actor;
}
makeClinician('dog','柯基医生',-3.05,.85);
makeClinician('rabbit','兔子护士',.4,1.7);
makeClinician('cat','猫咪护士',-.3,-2.25);
// Clinic routes stay on the open floor, clear of the scanner and waiting furniture.
function updateRoomPets(t){const time=t*.001;for(const [i,a] of staff.entries()){
  const speed=a.kind==='dog'?.55:a.kind==='rabbit'?.65:.36,u=time*speed+i*1.7;
  const rx=a.kind==='dog'?.32:a.kind==='rabbit'?.72:.62,rz=a.kind==='dog'?.85:a.kind==='rabbit'?.27:.14;
  const x=a.x+Math.sin(u)*rx,z=a.z+Math.cos(u)*rz;
  a.g.position.set(x,.12+Math.abs(Math.sin(time*5+i))*.045,z);
  a.g.rotation.y=Math.atan2(Math.cos(u)*rx,-Math.sin(u)*rz);
  a.legs.forEach((leg,j)=>leg.rotation.x=Math.sin(time*5+i+j*Math.PI)*.35);
  a.arms.forEach((arm,j)=>arm.rotation.x=Math.sin(time*5+i+j*Math.PI)*-.18);
  a.tag.position.set(x,2.03+Math.sin(time*2+i)*.025,z);
  a.tag.quaternion.copy(rc.quaternion);
}}
