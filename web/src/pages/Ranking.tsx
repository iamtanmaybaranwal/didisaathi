import Icon from "../components/Icon";
import { Card, Empty, ErrorBox, Loading, PageTitle } from "../components/ui";
import { useApi } from "../lib/useApi";

type Row = {
  member_id: string; name: string; name_en: string; role: string; rank: number | null; score: number | null;
  stars: number; quality: number | null; timing: number | null; perfection: number | null; orders: number;
  pieces: number; badges: string[]; weakest: string | null; leader_stars: number | null; leader_stars_n: number;
};

const PARTS: { key: "quality" | "timing" | "perfection"; hi: string; en: string; how: string }[] = [
  { key: "quality", hi: "गुणवत्ता", en: "Quality", how: "The leader's stars on photos and on each order (AI suggests)" },
  { key: "timing", hi: "समय पर", en: "Timing", how: "Pieces finished before the deadline" },
  { key: "perfection", hi: "पास हुए पीस", en: "Perfection", how: "Pieces accepted, out of pieces made" },
];

const BADGES: Record<string, { hi: string; en: string; cls: string }> = {
  star: { hi: "स्टार दीदी", en: "Star didi", cls: "bg-amber-100 text-amber-800 ring-amber-300" },
  most_on_time: { hi: "समय की पक्की", en: "Most on time", cls: "bg-sky-50 text-sky-700 ring-sky-200" },
  perfect_quality: { hi: "हर फ़ोटो पास", en: "100% quality", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  all_pieces_passed: { hi: "हर पीस पास", en: "Every piece passed", cls: "bg-violet-50 text-violet-700 ring-violet-200" },
  new: { hi: "नई दीदी", en: "New", cls: "bg-pink-50 text-rose-ink ring-pink-200" },
};

const TIP: Record<string, string> = {
  quality: "सिलाई और हैंडल एक बार जाँच लें · check stitching before the photo",
  timing: "रोज़ का टारगेट पूरा करें · keep up with the daily target",
  perfection: "हर पीस ध्यान से पूरा करें · finish every piece carefully",
};

const pct = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)}%`);

function Star({ fill, size }: { fill: number; size: number }) {
  const pts = "12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2";
  return (
    <span className="relative inline-block" style={{ width: size, height: size }}>
      <svg viewBox="0 0 24 24" width={size} height={size} className="absolute inset-0 text-pink-200" aria-hidden="true">
        <polygon points={pts} fill="currentColor" />
      </svg>
      <span className="absolute inset-y-0 left-0 overflow-hidden" style={{ width: `${fill * 100}%` }}>
        <svg viewBox="0 0 24 24" width={size} height={size} className="text-amber-400" aria-hidden="true">
          <polygon points={pts} fill="currentColor" />
        </svg>
      </span>
    </span>
  );
}

function Stars({ value, size = 16 }: { value: number; size?: number }) {
  return (
    <span className="inline-flex gap-0.5" aria-label={`${value} of 5 stars`} title={`${value} / 5`}>
      {[0, 1, 2, 3, 4].map((i) => <Star key={i} size={size} fill={Math.max(0, Math.min(1, value - i))} />)}
    </span>
  );
}

function Bar({ value }: { value: number | null }) {
  const w = value === null ? 0 : Math.round(value * 100);
  const tone = value === null ? "bg-pink-100" : value >= 0.9 ? "bg-emerald-500" : value >= 0.75 ? "bg-amber-400" : "bg-rose-500";
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-pink-100">
      <div className={`h-full rounded-full ${tone}`} style={{ width: `${w}%` }} />
    </div>
  );
}

function Badge({ id }: { id: string }) {
  const b = BADGES[id];
  if (!b) return null;
  return (
    <span className={`chip ring-1 ${b.cls}`} title={b.en}>
      {id === "star" ? <Icon name="star" size={12} /> : null}<span className="hi">{b.hi}</span>
    </span>
  );
}

function Podium({ rows }: { rows: Row[] }) {
  const tone = ["from-amber-300 to-yellow-200", "from-pink-200 to-rose-100", "from-pink-100 to-white"];
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {rows.map((r, i) => (
        <div key={r.member_id} className={`card relative overflow-hidden bg-gradient-to-br ${tone[Math.min(i, 2)]} p-4 text-center`}>
          <span className="absolute left-3 top-3 flex h-8 w-8 items-center justify-center rounded-full bg-white font-bold text-pink-700 shadow">
            {r.rank}
          </span>
          <span className="mx-auto mb-2 flex h-14 w-14 items-center justify-center rounded-full bg-white text-amber-500 shadow-md">
            <Icon name={r.role === "leader" ? "crown" : "star"} size={26} />
          </span>
          <p translate="no" className="notranslate hi text-lg font-bold text-rose-ink">{r.name}</p>
          <p className="text-xs text-mauve">{r.name_en}</p>
          <div className="mt-2 flex items-center justify-center gap-2">
            <Stars value={r.stars} size={18} />
            <span className="font-display text-xl font-bold text-rose-ink">{r.score?.toFixed(1)}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function LeaderStars({ rows }: { rows: Row[] }) {
  const rated = rows.filter((r) => r.leader_stars !== null).sort((a, b) => (b.leader_stars ?? 0) - (a.leader_stars ?? 0));
  return (
    <Card title="लीडर दीदी के स्टार" en="Stars from the leader: given from her phone for each photo and for each finished order">
      {!rated.length ? (
        <p className="hi text-sm text-mauve">
          अभी लीडर ने कोई स्टार नहीं दिए। जब कोई दीदी फ़ोटो भेजेगी या ऑर्डर पूरा होगा, लीडर दीदी को अपने फ़ोन पर हर दीदी के लिए 1 से 5 स्टार के बटन मिलेंगे।
        </p>
      ) : (
        <div className="space-y-2">
          {rated.map((r) => (
            <div key={r.member_id} className="grid grid-cols-[7.5rem_1fr_6.5rem] items-center gap-3 text-sm">
              <span translate="no" className="notranslate hi truncate font-semibold text-rose-ink">{r.name}</span>
              <span className="relative h-4 overflow-hidden rounded-full bg-amber-50 ring-1 ring-amber-200">
                <span className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-amber-300 to-amber-500"
                  style={{ width: `${((r.leader_stars ?? 0) / 5) * 100}%` }} />
              </span>
              <span className="flex items-center gap-1 whitespace-nowrap">
                <Stars value={r.leader_stars ?? 0} size={13} />
                <span className="text-xs font-bold text-rose-ink">{r.leader_stars?.toFixed(1)}</span>
              </span>
              <span className="col-span-3 -mt-1 text-[10px] text-mauve">{r.leader_stars_n} बार स्टार मिले · rated {r.leader_stars_n} times</span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

export default function Ranking() {
  const { data, error, loading } = useApi<{ members: Row[]; stars: { member_id: string; name: string; name_en: string }[];
    weights: Record<string, number>; last_orders: number }>("/api/ranking");
  const rows = data?.members ?? [];
  const podium = rows.filter((r) => r.badges.includes("star"));
  const onlyMine = rows.length === 1 && (data?.stars.length ?? 0) > 0 && !podium.some((p) => p.member_id === rows[0].member_id);
  return (
    <div className="space-y-5">
      <PageTitle hi="स्टार दीदी" en="Star didis: a rating for quality, timing and perfection, to celebrate good work and motivate everyone" />
      {loading ? <Loading /> : <ErrorBox error={error} />}

      <Card title="रेटिंग कैसे बनती है" en={`How the rating works: from each didi's last ${data?.last_orders ?? 5} finished orders, out of 5 stars`}>
        <div className="grid gap-2 sm:grid-cols-3">
          {PARTS.map((p) => (
            <div key={p.key} className="rounded-2xl bg-pink-50/70 p-3 ring-1 ring-pink-100">
              <p className="flex items-baseline justify-between">
                <span className="hi font-bold text-rose-ink">{p.hi} <span className="text-xs font-semibold text-mauve">· {p.en}</span></span>
                <span className="font-display text-lg font-bold text-pink-700">{Math.round((data?.weights?.[p.key] ?? 0) * 100)}%</span>
              </p>
              <p className="text-xs text-mauve">{p.how}</p>
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-mauve">
          The leader gives stars from her own phone: 1-5 for every photo (the AI suggests a number, and its number is used if
          she does not answer in 12 hours), and 1-5 for every didi, one by one, when an order is finished. Then every didi
          hears her own rating in Hindi with one simple tip, and the top 3 are announced as the group's star didis. A didi sees only her own score. Ratings are for recognition only: pay depends only on
          accepted pieces. The maths is plain code, not AI.
        </p>
      </Card>

      {podium.length ? (
        <div className="space-y-2">
          <h2 className="hi flex items-center gap-2 text-lg font-bold text-rose-ink"><Icon name="star" className="text-amber-500" /> इस बार की स्टार दीदी <span className="text-xs font-medium text-mauve">· Top {podium.length}</span></h2>
          <Podium rows={podium} />
        </div>
      ) : onlyMine ? (
        <Card>
          <p className="hi text-sm text-rose-ink">इस बार की स्टार दीदी: <b>{data!.stars.map((s) => s.name).join(", ")}</b></p>
        </Card>
      ) : null}

      <LeaderStars rows={rows} />

      <Card title="सबकी रेटिंग" en="Everyone's rating">
        {!loading && !rows.length ? <Empty hi="अभी कोई रेटिंग नहीं" en="No ratings yet: they appear after the first finished order" /> : null}
        <div className="divide-y divide-pink-100">
          {rows.map((r) => (
            <div key={r.member_id} className="grid gap-3 py-3 md:grid-cols-[2.5rem_minmax(160px,1.2fr)_minmax(150px,0.9fr)_2fr]">
              <span className={`flex h-9 w-9 items-center justify-center rounded-full font-bold ${r.rank && r.rank <= 3
                ? "bg-amber-400 text-white" : "bg-pink-100 text-pink-700"}`}>{r.rank ?? "–"}</span>
              <div className="min-w-0">
                <p className="hi font-bold text-rose-ink"><span translate="no" className="notranslate">{r.name}</span>{r.role === "leader" ? <span className="ml-1 text-xs text-mauve">(लीडर)</span> : null}</p>
                <p className="text-xs text-mauve">{r.name_en} · {r.orders} orders · {r.pieces} pieces passed</p>
                <div className="mt-1 flex flex-wrap gap-1">{r.badges.map((b) => <Badge key={b} id={b} />)}</div>
              </div>
              <div>
                {r.score !== null ? (
                  <>
                    <div className="flex items-center gap-2"><Stars value={r.stars} /><span className="font-display text-lg font-bold text-rose-ink">{r.score.toFixed(1)}</span></div>
                    {r.weakest ? <p className="hi mt-1 text-[11px] text-mauve">सुझाव: {TIP[r.weakest]}</p> : null}
                  </>
                ) : <p className="text-xs text-mauve">Rating after her first finished order</p>}
              </div>
              <div className="grid gap-1.5">
                {PARTS.map((p) => (
                  <div key={p.key} className="grid grid-cols-[6.5rem_1fr_2.5rem] items-center gap-2 text-xs">
                    <span className="hi text-mauve">{p.hi}</span>
                    <Bar value={r[p.key]} />
                    <span className="text-right font-semibold text-rose-ink">{pct(r[p.key])}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
