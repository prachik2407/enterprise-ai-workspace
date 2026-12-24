export function Brand() {
  return (
    <div className="brand">
      <svg viewBox="0 0 40 40" aria-hidden="true">
        <rect width="40" height="40" rx="12" fill="#6550df" />
        <path d="M20 8 33 15 20 22 7 15Z" fill="#fff" />
        <path
          d="m8 20 12 6.5L32 20M8 25l12 6.5L32 25"
          fill="none"
          stroke="white"
          strokeWidth="2.3"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      </svg>
      <span>
        Enterprise <b>AI</b>
      </span>
    </div>
  );
}

export function Art() {
  return (
    <svg
      className="art"
      viewBox="0 0 290 134"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="paper" x2="1" y2="1">
          <stop stopColor="#fff" />
          <stop offset="1" stopColor="#ded7ff" />
        </linearGradient>
        <linearGradient id="purple" x2=".84" y2="1">
          <stop stopColor="#a896ff" />
          <stop offset=".55" stopColor="#8068f4" />
          <stop offset="1" stopColor="#5943cf" />
        </linearGradient>
        <linearGradient id="rim">
          <stop stopColor="#9983ff" />
          <stop offset="1" stopColor="#4831af" />
        </linearGradient>
        <radialGradient id="halo">
          <stop stopColor="#beafff" stopOpacity=".7" />
          <stop offset="1" stopColor="#ebe4ff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="145" cy="79" rx="144" ry="55" fill="url(#halo)" />
      <g stroke="#d8d1fb" fill="none" strokeDasharray="3 4">
        <ellipse
          cx="145"
          cy="77"
          rx="114"
          ry="27"
          transform="rotate(-11 145 77)"
        />
        <ellipse
          cx="145"
          cy="77"
          rx="102"
          ry="21"
          transform="rotate(19 145 77)"
        />
      </g>
      <g transform="translate(113 13) rotate(-16 33 44)">
        <rect y="6" width="65" height="87" rx="9" fill="#bcaffb" />
        <rect
          width="65"
          height="88"
          rx="9"
          fill="url(#paper)"
          stroke="#c6bbfb"
        />
        <path
          d="M12 17h28M12 27h40M12 37h32M12 47h27M12 57h24"
          stroke="#b5a8fa"
          strokeWidth="4"
          strokeLinecap="round"
        />
      </g>
      <g transform="translate(134 29) rotate(12 33 44)">
        <rect x="2" y="4" width="67" height="85" rx="11" fill="url(#rim)" />
        <rect
          width="67"
          height="85"
          rx="11"
          fill="url(#purple)"
          stroke="#a493ff"
        />
        <path
          d="M32 19Q34 40 53 43Q34 45 32 66Q29 45 11 43Q29 40 32 19M50 11Q51 20 59 21Q51 22 50 30Q49 22 41 21Q49 20 50 11"
          fill="white"
        />
      </g>
      <path
        d="M78 29q1 10 10 11-9 1-10 11-1-10-10-11 9-1 10-11M228 79q1 7 8 8-7 1-8 8-1-7-8-8 7-1 8-8"
        fill="#9884ff"
      />
      <g fill="#beb0ff">
        <circle cx="211" cy="22" r="3" />
        <circle cx="59" cy="82" r="3" />
        <circle cx="89" cy="101" r="2" />
      </g>
    </svg>
  );
}
