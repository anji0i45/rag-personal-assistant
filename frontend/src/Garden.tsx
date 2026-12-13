import { useId } from 'react'

export function Bloom({ className = '' }: { className?: string }) {
  return <svg className={className} viewBox="-40 -40 80 80" aria-hidden="true">
    {[0,72,144,216,288].map(a => <path key={a} transform={'rotate('+a+')'}
      d="M0 5C-29 -9 -17 -43 -1 -34Q0 -31 2 -35C22 -42 25 -10 0 5" fill="currentColor" opacity=".84"/>)}
    <circle r="8" fill="#fff1c6"/>
    {[0,60,120,180,240,300].map(a => <circle key={a} transform={'rotate('+a+')'} cy="-12" r="2" fill="#fff7df"/>)}
  </svg>
}

export function Garden({ side }: { side: 'left' | 'right' | 'foot' }) {
  const id = useId().replace(/:/g, '')
  const paint = (name: string) => 'url(#'+id+name+')'
  function flower(x:number,y:number,s:number,angle:number,light=false) {
    return <g transform={`translate(${x} ${y}) scale(${s}) rotate(${angle})`}>
      {[0,73,143,215,287].map((a,i) => <g key={a} transform={`rotate(${a}) scale(${1-i*.012} ${i%2 ? .92 : 1})`}>
        <path d="M0 4C-17 -2 -48 -28 -34 -55C-28 -68 -12 -74 -4 -66L0 -60Q2 -71 14 -70C39 -68 43 -38 29 -21Q18 -6 0 4Z"
          fill={paint(light ? 'ivory':'pink')} stroke="#ed99ac" strokeWidth=".75" opacity=".95"/>
        <path d="M-1 -3Q-16 -18 -17 -43M0 -5L-2 -39M4 -7Q20 -28 18 -50M1 -8L7 -30M-5 -7Q-20 -20 -26 -34"
          fill="none" stroke="#c55274" strokeWidth="1" opacity=".24"/>
      </g>)}
      {Array.from({length:19},(_,i) => <g key={i} transform={`rotate(${i*137.5}) scale(${.54+(i%5)*.115})`}>
        <path d="M0 1Q-4 -14 2 -26" fill="none" stroke="#ba4864" strokeWidth="1.3"/>
        <ellipse cx="2" cy="-26" rx="2.4" ry="3" fill={i%3 ? '#df873d':'#a74b42'}/>
      </g>)}
      <circle r="5" fill="#ffce79"/>
    </g>
  }
  function leaf(x:number,y:number,a:number,s=1) {
    return <g transform={`translate(${x} ${y}) rotate(${a}) scale(${s})`}>
      <path d="M0 0Q-9 -39 68 -36Q43 5 0 0" fill={paint('leaf')}/>
      <path d="M0 0Q20 -19 62 -34M18 -14L23 -24M32 -21L49 -20" fill="none" stroke="#668061" opacity=".56"/>
    </g>
  }
  function bud(x:number,y:number,a:number,s=1) {
    return <g transform={`translate(${x} ${y}) rotate(${a}) scale(${s})`}>
      <path d="M0 0C-26 -10 -10 -35 1 -39C21 -33 14 -5 0 0" fill={paint('pink')} stroke="#df7c98"/>
      <path d="M0 -1Q14 -27 -1 -37" fill="none" stroke="#e67691"/>
      <path d="M0 2Q-12 -2 -13 -16L-1 -6L12 -16Q10 -5 0 2" fill="#889369"/>
    </g>
  }
  return <svg aria-hidden="true" className={'garden '+side} viewBox="0 0 460 335" fill="none">
    <defs>
      <linearGradient id={id+'pink'} x2="0" y2="1">
        <stop stopColor="#ffdee5"/><stop offset=".52" stopColor="#ffaabe"/><stop offset="1" stopColor="#ec6386"/>
      </linearGradient>
      <linearGradient id={id+'ivory'} x2="0" y2="1">
        <stop stopColor="#fffcf5"/><stop offset=".6" stopColor="#ffe2e6"/><stop offset="1" stopColor="#ff9aac"/>
      </linearGradient>
      <linearGradient id={id+'leaf'} x2=".75" y2="1">
        <stop stopColor="#dfe2b5"/><stop offset="1" stopColor="#8fa881"/>
      </linearGradient>
    </defs>
    <g stroke="#946254" strokeLinecap="round">
      <path d="M-15 17Q81 115 216 97T395 45Q307 100 215 91T-10 -10" fill="#995e54"/>
      <path d="M48 58Q88 124 99 197Q109 252 173 274M94 159Q142 169 198 219M197 95Q208 50 249 9M271 89Q324 108 371 162" strokeWidth="3"/>
      <path d="M101 193Q65 220 51 291M121 246Q108 266 128 303M327 118Q364 118 413 84M152 88Q134 61 143 30M176 202L224 190M389 48L430 42" strokeWidth="2"/>
    </g>
    {leaf(105,77,-60)}{leaf(140,84,-28)}{leaf(212,82,28)}{leaf(250,94,93)}
    {leaf(277,89,-25,.8)}{leaf(333,67,-38,.7)}{leaf(395,45,39,.55)}
    {leaf(326,118,115,.6)}{leaf(147,181,4,.68)}{leaf(100,195,180,.8)}
    {leaf(52,273,156,.67)}{leaf(121,245,46,.76)}{leaf(31,52,131)}
    {leaf(95,151,203,.9)}{leaf(166,272,69,.65)}{leaf(375,108,28,.66)}
    {bud(144,32,-10,.65)}{bud(248,10,46,.7)}{bud(198,218,137,.84)}
    {bud(427,43,83,.65)}{bud(413,84,51,.68)}{bud(50,290,191,.7)}{bud(128,301,173,.55)}
    {flower(37,54,1.04,13,true)}{flower(212,78,.65,29,true)}{flower(306,89,.63,-15)}
    {flower(371,162,.44,45,true)}{flower(111,88,.89,-11)}
    {flower(65,153,.68,27,true)}{flower(111,208,.58,20)}{flower(166,271,.4,6,true)}
  </svg>
}
