// Original island residents. The same portraits appear at the park and in the game.
const residents = {
  apple: { fur:'#aa6841', cheek:'#ffc995', top:'#f18c68', sky:'#bde6ee', field:'#87ba72' },
  exercise: { fur:'#eb9b4e', cheek:'#fff3d5', top:'#3ba995', sky:'#addddd', field:'#77b899' },
  dodge: { fur:'#ee7845', cheek:'#fff5e2', top:'#ebaa37', sky:'#ffe2a3', field:'#8ab181' },
  blink: { fur:'#fffaf1', cheek:'#f6d6d1', top:'#9780c5', sky:'#d8d4f4', field:'#9fa9c8' }
};

function portrait(id) {
  const {fur,cheek,top}=residents[id];
  const ears=[-1,1].map(side=>`<g transform="scale(${side} 1)">
    ${id==='apple' ? '<circle cx="32" cy="-27" r="15"/><circle cx="32" cy="-27" r="9" fill="#713f33"/>' :
      id==='blink' ? '<ellipse transform="rotate(12 19 -40)" cx="19" cy="-40" rx="12" ry="33"/><ellipse transform="rotate(12 19 -40)" cx="19" cy="-43" rx="6" ry="24" fill="#ffbbaf"/>' :
      '<path d="M9 -33Q39 -66 42 -51L39 -6Z"/><path d="M22 -32L37 -46 34 -17Z" fill="#9f503c"/>'}
  </g>`).join('');
  return `<g fill="${fur}">
    ${ears}
    <path d="M-44 2Q-44 -39 0 -39T44 2L49 11Q35 38 0 38T-49 11Z"/>
    <path fill="${cheek}" d="M-46 13Q-32 7 -18 13Q0 -11 18 13Q32 7 46 13Q31 38 0 38T-46 13"/>
    ${id==='exercise'?'<path fill="#fff3d5" d="M-5 -39L-13 11H13L5 -39Z"/>':''}
    <g class="eyes" fill="#2c3937"><ellipse rx="4.5" ry="6" cx="-19" cy="-3"/><ellipse rx="4.5" ry="6" cx="19" cy="-3"/>
      <g fill="white"><circle r="1.4" cx="-20" cy="-5"/><circle r="1.4" cx="18" cy="-5"/></g></g>
    <g fill="#eb8774" opacity=".65"><ellipse cx="-29" cy="8" rx="7" ry="4"/><ellipse cx="29" cy="8" rx="7" ry="4"/></g>
    <path fill="#303939" d="M-7 7Q0 4 7 7Q8 10 0 14Q-8 10 -7 7"/>
    <path d="M-10 16Q0 26 10 16" stroke="#55392e" stroke-width="2.4" stroke-linecap="round" fill="none"/>
    <path d="M-21 33L-18 47 0 40 18 47 21 33 0 37Z" fill="${top}"/>
  </g>`;
}
export function gameIcon(id) {
  return `<svg viewBox="-55 -67 110 121" aria-hidden="true">${portrait(id)}</svg>`;
}

export function parkArt(id) {
  const {sky,field,top}=residents[id];
  const trees=[36,106,465,523].map((x,i)=>`<g transform="translate(${x} ${245+i%2*22})">
    <path fill="#936143" d="M-7 -86H6L10 20H-12Z"/>
    <path fill="#477d62" d="M-60 -43L-24 -118 14 -124 55 -76 48 -37 -4 -15Z"/>
    <path fill="#6ea76e" d="M-60 -43L-24 -118 14 -124 22 -57 -11 -31Z"/>
    <path fill="#95c673" d="M-60 -43L-24 -118 14 -124 -8 -76Z"/>
    ${id==='apple'?'<g fill="#e65242"><circle r="10" cx="-13" cy="-83"/><circle r="11" cx="22" cy="-62"/></g>':''}
    </g>`).join('');
  const props={
    apple:'<path d="M-38 -17Q-49 -54 0 -45Q48 -57 38 -13Q28 27 0 16Q-32 27 -38 -17" fill="#eb5947"/><path d="M0 -45Q0 -70 29 -65Q27 -45 0 -45" fill="#487e4a"/>',
    exercise:'<circle cy="-18" r="34" fill="#fff4dd" stroke="#27776e" stroke-width="6"/><path d="M-17 -21v-7m34 7v-7m-34 18q17 20 34 0" stroke="#27776e" stroke-width="5" stroke-linecap="round" fill="none"/>',
    dodge:'<path d="M-22 12V-71" stroke="#344843" stroke-width="6"/><path d="M-20 -70h68v46h-68z" fill="white"/><path d="M-20 -70h23v23h-23zM25 -70h23v23H25zM3 -47h22v23H3z" fill="#304747"/>',
    blink:'<path d="M0 -67L13 -39 45 -37 22 -14 28 14 0 1 -28 14 -22 -14 -45 -37 -13 -39Z" fill="#ffce56" stroke="#ffe7a2" stroke-width="5"/>'
  };
  return `<svg viewBox="0 0 560 428" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <rect width="560" height="428" fill="${sky}"/>
    <circle cx="399" cy="88" r="44" fill="#fffae0"/>
    <path fill="#fffcf3" d="M15 97l30-18 25-1 18-20 51-5 23 22 28 5 24 17ZM332 111l29-18 33 2 32-24 40 6 32 34Z"/>
    <path fill="#6dabb6" d="M0 201L119 131 212 193 292 139 335 176 487 139 560 192V300H0Z"/>
    <path fill="#92cfc8" d="M0 203H560V321H0Z"/>
    <path fill="${field}" d="M0 233Q171 191 335 238L560 208V449H0Z"/>
    ${trees}
    <path d="M0 327Q245 248 560 319V428H0Z" fill="#f5d4a0"/>
    <ellipse cx="277" cy="364" rx="129" ry="17" fill="#b38a5e" opacity=".36"/>
    <g transform="translate(274 214) scale(2.06)">
      <path fill="${top}" d="M-32 27L-49 61 -23 74 21 74 51 59 32 27Z"/>
      <g class="coach-face">${portrait(id)}</g>
      <ellipse cx="-39" cy="54" rx="13" ry="12" fill="#fff3df"/>
      <ellipse cx="39" cy="54" rx="13" ry="12" fill="#fff3df"/>
    </g>
    <g transform="translate(389 320)">${props[id]}</g>
    <path d="M0 362l85-18 48 17 67 67H0ZM560 334l-68 8-72 86h140Z" fill="${field}"/>
    <g fill="#fff9d2"><circle cx="82" cy="379" r="7"/><circle cx="105" cy="393" r="5"/><circle cx="511" cy="377" r="8"/></g>
  </svg>`;
}
