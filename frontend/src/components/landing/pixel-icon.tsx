import clsx from "clsx";

/** 9-column dot-matrix icons, drawn as lit dots on a faint grid. */
const ICONS = {
  describe: [
    ".........",
    ".X.......",
    "..X......",
    "...X.....",
    "..X......",
    ".X.......",
    ".........",
    "....XXXX.",
    ".........",
  ],
  target: [
    "...XXX...",
    ".XX...XX.",
    ".X.....X.",
    "X...X...X",
    "X..XXX..X",
    "X...X...X",
    ".X.....X.",
    ".XX...XX.",
    "...XXX...",
  ],
  grid: [
    ".........",
    ".XXX.XXX.",
    ".XXX.XXX.",
    ".XXX.XXX.",
    ".........",
    ".XXX.XXX.",
    ".XXX.XXX.",
    ".XXX.XXX.",
    ".........",
  ],
  build: [
    ".........",
    "....X....",
    ".....X...",
    "......X..",
    "XXXXXXXX.",
    "......X..",
    ".....X...",
    "....X....",
    ".........",
  ],
  terminal: [
    ".........",
    "XXXXXXXXX",
    "X.......X",
    "X.X.....X",
    "X..X....X",
    "X.X..XX.X",
    "X.......X",
    "XXXXXXXXX",
    ".........",
  ],
  loop: [
    ".........",
    "...XXX...",
    "..X...X..",
    ".X.....X.",
    ".X.....X.",
    ".X.....X.",
    "..X...X..",
    "...XXX...",
    ".........",
  ],
  flask: [
    "..XXXXX..",
    "...X.X...",
    "...X.X...",
    "..X...X..",
    ".X.....X.",
    "X..XXX..X",
    "X.XXXXX.X",
    ".XXXXXXX.",
    ".........",
  ],
  shield: [
    "XXXXXXXXX",
    "X.......X",
    "X...X...X",
    "X..XXX..X",
    "X...X...X",
    ".X.....X.",
    "..X...X..",
    "...X.X...",
    "....X....",
  ],
  eye: [
    ".........",
    ".........",
    "..XXXXX..",
    ".X..X..X.",
    "X..XXX..X",
    ".X..X..X.",
    "..XXXXX..",
    ".........",
    ".........",
  ],
  container: [
    ".........",
    "XXXXXXXXX",
    "X.X.X.X.X",
    "X.X.X.X.X",
    "X.X.X.X.X",
    "X.X.X.X.X",
    "XXXXXXXXX",
    ".X.....X.",
    ".........",
  ],
  stamp: [
    "...XXX...",
    "...XXX...",
    "....X....",
    "....X....",
    ".XXXXXXX.",
    ".X.....X.",
    "XXXXXXXXX",
    ".........",
    ".XXXXXXX.",
  ],
  deploy: [
    "....X....",
    "...XXX...",
    "..X.X.X..",
    ".X..X..X.",
    "....X....",
    "....X....",
    ".........",
    "X.......X",
    "XXXXXXXXX",
  ],
  check: [
    ".........",
    "........X",
    ".......XX",
    "......XX.",
    "X....XX..",
    "XX..XX...",
    ".XXXX....",
    "..XX.....",
    ".........",
  ],
  user: [
    "...XXX...",
    "..X...X..",
    "..X...X..",
    "...XXX...",
    ".........",
    ".XXXXXXX.",
    "X.......X",
    "X.......X",
    ".........",
  ],
} as const;

export type PixelIconName = keyof typeof ICONS;

/** Which icon stands for each stage of the line and each member of the crew. */
export const STAGE_ICON: Record<string, PixelIconName> = {
  plan: "target",
  design: "grid",
  code: "terminal",
  test: "flask",
  secure: "shield",
  review: "eye",
  package: "container",
  approve: "stamp",
  deploy: "deploy",
};

export const AGENT_ICON: Record<string, PixelIconName> = {
  planner: "target",
  architect: "grid",
  developer: "terminal",
  qa: "flask",
  security: "shield",
  reviewer: "eye",
  devops: "container",
  user: "user",
};

export function PixelIcon({
  name,
  size = 36,
  className,
  grid = true,
  ripple = false,
}: {
  name: PixelIconName;
  size?: number;
  className?: string;
  /** show the unlit dots of the matrix too */
  grid?: boolean;
  /** lit dots swell outwards from the centre on hover of a parent .group */
  ripple?: boolean;
}) {
  const rows = ICONS[name];
  return (
    <svg viewBox="0 0 9 9" width={size} height={size} className={clsx("shrink-0", className)} aria-hidden>
      {rows.flatMap((row, y) =>
        row.split("").map((c, x) => {
          const on = c === "X";
          if (!on && !grid) return null;
          const delay = Math.hypot(x - 4, y - 4) * 45;
          return (
            <circle
              key={`${x}-${y}`}
              cx={x + 0.5}
              cy={y + 0.5}
              r={on ? 0.36 : 0.16}
              className={clsx(
                on ? "fill-current" : "fill-white/[0.09]",
                on && ripple && "origin-center transition-[transform,opacity] duration-500 [transform-box:fill-box] group-hover:scale-125",
              )}
              style={on && ripple ? { transitionDelay: `${delay}ms` } : undefined}
            />
          );
        }),
      )}
    </svg>
  );
}
