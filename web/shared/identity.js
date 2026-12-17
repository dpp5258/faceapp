// Both surfaces use the same built-in portraits and account sections.
const SkinIdentity = (() => {
  'use strict';
  const avatars={raccoon:'浣熊',fox:'狐狸',bear:'小熊',rabbit:'白兔'};
  const avatar=id=>{
    const fur={raccoon:'#99806a',fox:'#e77a41',bear:'#ae6a3d',rabbit:'#fff9eb'}[id];
    return `<svg viewBox="-55 -66 110 116" aria-hidden="true">
      <g fill="${fur}">${[-1,1].map(s=>`<g transform="scale(${s} 1)">
        ${id==='fox'?'<path d="M8-26 42-54 39-3"/>':id==='rabbit'?'<ellipse cx="19" cy="-34" rx="13" ry="32"/><ellipse cx="19" cy="-38" rx="6" ry="21" fill="#fab0a2"/>':'<circle cx="31" cy="-26" r="17"/><circle cx="31" cy="-26" r="10" fill="#674437"/>'}
      </g>`).join('')}<ellipse cy="1" rx="46" ry="39"/></g>
      <path fill="#fff2d7" d="M-44 9Q-24 4 0 12Q24 4 44 9Q37 42 0 41T-44 9"/>
      ${id==='raccoon'?'<path fill="#463c3c" d="M-46 9Q-22-30 0 1Q22-30 46 9Q23 20 0 9Q-23 20-46 9"/>':''}
      <g fill="#222b32"><circle cx="-18" cy="-1" r="5"/><circle cx="18" cy="-1" r="5"/><ellipse cy="11" rx="7" ry="5"/></g>
      <path stroke="white" stroke-width="3" stroke-linecap="round" d="M-19-3h.1M17-3h.1"/>
      <path d="M-9 20q9 10 18 0" fill="none" stroke="#623729" stroke-width="3" stroke-linecap="round"/>
      <path fill="#c5583a" d="M-16 35 0 41 16 35V49L0 43-16 49Z"/></svg>`;
  };

  const sections = {account:'card', security:'security', activity:'log', privacy:'data'};
  function section(view) {
    return Object.hasOwn(sections,view) ? sections[view] : 'card';
  }
  function view(section) {
    return Object.keys(sections).find(key => sections[key] === section) || 'account';
  }
  function portrait(id) {
    return avatar(Object.hasOwn(avatars,id) ? id : 'raccoon');
  }
  function logGroup(group) {
    return ['login','action','guard'].includes(group) ? group : 'login';
  }
  return {avatars, avatar:portrait, section, view, logGroup};
})();
