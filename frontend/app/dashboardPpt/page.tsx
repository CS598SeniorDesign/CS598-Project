"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import ShowMoreButton from "@/app/community/components/ShowMoreButton";
import { ChatNavLink } from "@/components/chat/ChatProvider";
import RecommendationStrip from "@/components/recommendations/RecommendationStrip";

type ApiGame = {
  bgg_id: number;
  primary_name: string;
  thumbnail_url: string | null;
  average_rating: number | null;
};

type ApiPlayer = {
  id: number;
  user: string | null;
  guest_name: string;
  score: number | null;
  is_winner: boolean;
};

type ApiPlay = {
  id: number;
  game: ApiGame;
  play_date: string;
  play_time_minutes: number | null;
  quantity: number;
  players: ApiPlayer[];
};

type FeedActivity = {
  id: string;
  type: "play" | "library" | "wishlist";
  actor: {
    user_id: string;
    display_name: string;
    is_you: boolean;
  } | null;
  game: ApiGame;
  occurred_at: string;
};

type Friend = {
  user_id: string;
  display_name: string;
};

type Loadable<T> = {
  data: T;
  loading: boolean;
  error: string;
};

const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const cardClass =
  "rounded-2xl bg-surface p-5 shadow-lg transition duration-300 hover:shadow-xl hover:shadow-indigo-500/10";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isGame(value: unknown): value is ApiGame {
  if (!isRecord(value)) return false;

  return (
    typeof value.bgg_id === "number" && typeof value.primary_name === "string"
  );
}

function isPlay(value: unknown): value is ApiPlay {
  if (!isRecord(value)) return false;

  return (
    typeof value.id === "number" &&
    typeof value.play_date === "string" &&
    isGame(value.game) &&
    Array.isArray(value.players)
  );
}

function isFeedActor(value: unknown): boolean {
  if (value === null) return true;
  if (!isRecord(value)) return false;

  return (
    typeof value.user_id === "string" && typeof value.display_name === "string"
  );
}

function isFeedActivity(value: unknown): value is FeedActivity {
  if (!isRecord(value)) return false;

  return (
    typeof value.id === "string" &&
    ["play", "library", "wishlist"].includes(String(value.type)) &&
    typeof value.occurred_at === "string" &&
    isGame(value.game) &&
    isFeedActor(value.actor)
  );
}

function isFriend(value: unknown): value is Friend {
  if (!isRecord(value)) return false;

  return (
    typeof value.user_id === "string" && typeof value.display_name === "string"
  );
}

function extractResults(data: unknown): unknown[] {
  if (Array.isArray(data)) return data;

  if (isRecord(data) && Array.isArray(data.results)) {
    return data.results;
  }

  throw new Error("Unexpected API response.");
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Unable to load data.";
}

function useApiList<T>(
  url: string,
  validator: (value: unknown) => value is T,
): Loadable<T[]> {
  const [data, setData] = useState<T[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch(url, {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error(`Request failed (${response.status}).`);
        }

        const payload: unknown = await response.json();
        const results = extractResults(payload);

        if (!controller.signal.aborted) {
          setData(results.filter(validator));
        }
      } catch (caught) {
        if (!controller.signal.aborted) {
          setError(getErrorMessage(caught));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => controller.abort();
  }, [url, validator]);

  return { data, loading, error };
}

function useProfileName(): Loadable<string> {
  const [data, setData] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch("/api/v1/profile/", {
          credentials: "same-origin",
          cache: "no-store",
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error("Unable to load profile.");
        }

        const payload: unknown = await response.json();

        if (
          isRecord(payload) &&
          typeof payload.display_name === "string" &&
          !controller.signal.aborted
        ) {
          setData(payload.display_name);
        }
      } catch (caught) {
        if (!controller.signal.aborted) {
          setError(getErrorMessage(caught));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => controller.abort();
  }, []);

  return { data, loading, error };
}

function useAvatar(): string | null {
  const [avatar, setAvatar] = useState<string | null>(null);

  useEffect(() => {
    const stored = localStorage.getItem("userAvatar");
    if (stored) {
      // Synchronize browser-only avatar after hydration.
      queueMicrotask(() => setAvatar(stored));
    }
  }, []);

  return avatar;
}

function getCsrfToken(): string | null {
  const entry = document.cookie
    .split("; ")
    .find((item) => item.startsWith("csrf_token="));

  return entry ? decodeURIComponent(entry.slice("csrf_token=".length)) : null;
}

function UserMenu() {
  const router = useRouter();
  const profile = useProfileName();
  const avatar = useAvatar();
  const menuRef = useRef<HTMLDivElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");

  useEffect(() => {
    function onPointerDown(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setMenuOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  async function handleLogout() {
    if (loggingOut) return;
    setLoggingOut(true);
    setLogoutError("");
    try {
      const csrfToken = getCsrfToken();
      if (!csrfToken)
        throw new Error("Missing CSRF token. Refresh and try again.");
      const response = await fetch("/_allauth/browser/v1/auth/session", {
        method: "DELETE",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken },
      });
      if (!response.ok && response.status !== 401) {
        throw new Error("Unable to log out.");
      }
      setMenuOpen(false);
      router.replace("/login");
      router.refresh();
    } catch (caught) {
      setLogoutError(getErrorMessage(caught));
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <div ref={menuRef} className="relative flex flex-col items-end gap-2">
      <button
        type="button"
        aria-label="Account menu"
        aria-expanded={menuOpen}
        aria-controls="dashboard-account-menu"
        onClick={() => setMenuOpen((open) => !open)}
        className="flex items-center gap-3 rounded-lg p-2 hover:bg-surface-hover"
      >
        {avatar?.startsWith("/avatars/") ? (
          <Image
            src={avatar}
            alt=""
            width={32}
            height={32}
            className="h-8 w-8 rounded-full object-cover"
          />
        ) : (
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-600 text-white text-sm font-bold">
            {profile.data.charAt(0).toUpperCase() || "?"}
          </span>
        )}
        <span className="max-w-36 truncate text-sm font-medium">
          {profile.loading ? "Loading..." : profile.data || "My Profile"}
        </span>
        <span aria-hidden="true" className="text-xs">
          {menuOpen ? "▲" : "▼"}
        </span>
      </button>
      {menuOpen && (
        <div
          id="dashboard-account-menu"
          className="absolute right-0 top-full z-50 mt-2 w-48 rounded-xl border border-border bg-surface p-2 shadow-xl"
        >
          <Link
            href="/profile"
            onClick={() => setMenuOpen(false)}
            className="block rounded-lg px-3 py-2 text-sm hover:bg-surface-hover"
          >
            My Profile
          </Link>
          <Link
            href="/settings"
            onClick={() => setMenuOpen(false)}
            className="block rounded-lg px-3 py-2 text-sm hover:bg-surface-hover"
          >
            Settings
          </Link>
          <div className="my-2 border-t border-border" />
          <button
            type="button"
            onClick={() => void handleLogout()}
            disabled={loggingOut}
            className="w-full rounded-lg px-3 py-2 text-left text-sm text-red-300 [html[data-theme=light]_&]:text-red-700 hover:bg-surface-hover disabled:opacity-50"
          >
            {loggingOut ? "Logging Out..." : "Log Out"}
          </button>
        </div>
      )}
      {logoutError && (
        <p
          role="alert"
          className="text-xs text-red-400 [html[data-theme=light]_&]:text-red-700"
        >
          {logoutError}
        </p>
      )}
    </div>
  );
}

function DashboardNavbar() {
  return (
    <header className="flex flex-wrap items-center justify-between gap-4 bg-gradient-to-r from-surface to-background px-4 py-4 shadow-xl sm:px-8">
      <Link href="/dashboardPpt" className="text-xl font-bold">
        QuestLog
      </Link>

      <nav
        aria-label="Dashboard navigation"
        className="flex flex-wrap items-center gap-4 text-subtle lg:gap-10"
      >
        <Link href="/library" className="hover:text-foreground">
          Game Library
        </Link>
        <Link href="/recommendations" className="hover:text-foreground">
          Recommendations for you
        </Link>
        <Link href="/community" className="hover:text-foreground">
          Weeple
        </Link>
        <Link href="/analytics" className="hover:text-foreground">
          Your Analytics
        </Link>
        <ChatNavLink />
      </nav>

      <UserMenu />
    </header>
  );
}

function StatusMessage({
  loading,
  error,
  empty,
  hasData,
  loadingText,
  emptyText,
}: {
  loading: boolean;
  error: string;
  empty: boolean;
  hasData?: boolean;
  loadingText: string;
  emptyText: string;
}) {
  if (loading) {
    return <p className="text-sm text-muted">{loadingText}</p>;
  }

  if (error) {
    return (
      <p
        role="alert"
        className="text-sm text-red-400 [html[data-theme=light]_&]:text-red-700"
      >
        {error}
      </p>
    );
  }

  if (empty && !hasData) {
    return <p className="text-sm text-muted">{emptyText}</p>;
  }

  return null;
}

function GameCover({
  game,
  width = 48,
  height = 48,
  className = "h-12 w-12 rounded-lg object-cover",
}: {
  game: ApiGame;
  width?: number;
  height?: number;
  className?: string;
}) {
  if (!game.thumbnail_url) {
    return (
      <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-surface-hover text-xl">
        🎲
      </div>
    );
  }

  return (
    <Image
      unoptimized
      src={game.thumbnail_url}
      alt={game.primary_name}
      width={width}
      height={height}
      className={className}
    />
  );
}

function uniqueRecentGames(plays: ApiPlay[]): ApiPlay[] {
  const seen = new Set<number>();

  return plays.filter((play) => {
    if (seen.has(play.game.bgg_id)) return false;

    seen.add(play.game.bgg_id);
    return true;
  });
}

function RecentlyPlayed({ state }: { state: Loadable<ApiPlay[]> }) {
  const games = useMemo(() => uniqueRecentGames(state.data), [state.data]);

  return (
    <section className={`${cardClass} min-w-0 lg:col-span-2`}>
      <h2 className="mb-4 text-subtle">Recently Played</h2>

      <StatusMessage
        loading={state.loading}
        error={state.error}
        empty={games.length === 0}
        loadingText="Loading recently played games..."
        emptyText="No plays logged yet. Log a play to see your games here."
      />

      <div className="grid max-h-[24rem] grid-cols-2 content-start gap-3 overflow-y-auto pr-2 sm:grid-cols-4 xl:grid-cols-6">
        {games.map(({ game }) => (
          <Link
            key={game.bgg_id}
            href={`/games/${game.bgg_id}`}
            className="block min-w-0 rounded-lg bg-background p-2 hover:bg-surface-hover"
          >
            <div className="min-w-0">
              <div className="relative mb-2 h-24 w-full overflow-hidden rounded-lg bg-surface">
                {game.thumbnail_url ? (
                  <Image
                    src={game.thumbnail_url}
                    alt={game.primary_name}
                    fill
                    unoptimized
                    sizes="(max-width: 640px) 50vw, 20vw"
                    className="object-contain"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center text-2xl">
                    🎲
                  </div>
                )}
              </div>

              <p
                className="line-clamp-2 h-10 text-sm font-semibold"
                title={game.primary_name}
              >
                {game.primary_name}
              </p>

              {typeof game.average_rating === "number" && (
                <p className="text-xs text-[#FFBF00] [html[data-theme=light]_&]:text-amber-700">
                  BGG {game.average_rating.toFixed(1)}/10
                </p>
              )}
            </div>
          </Link>
        ))}
      </div>
    </section>
  );
}

function makeCalendarCells(month: Date): (number | null)[] {
  const year = month.getFullYear();
  const monthIndex = month.getMonth();
  const offset = (new Date(year, monthIndex, 1).getDay() + 6) % 7;
  const count = new Date(year, monthIndex + 1, 0).getDate();

  return [
    ...Array.from({ length: offset }, () => null),
    ...Array.from({ length: count }, (_, index) => index + 1),
  ];
}

function makePlayCounts(plays: ApiPlay[]): Map<string, number> {
  const counts = new Map<string, number>();

  for (const play of plays) {
    counts.set(play.play_date, (counts.get(play.play_date) ?? 0) + 1);
  }

  return counts;
}

function dateKeyForDay(month: Date, day: number): string {
  const year = month.getFullYear();
  const monthNumber = String(month.getMonth() + 1).padStart(2, "0");
  const dayNumber = String(day).padStart(2, "0");

  return `${year}-${monthNumber}-${dayNumber}`;
}

function CalendarCell({
  day,
  month,
  counts,
}: {
  day: number | null;
  month: Date;
  counts: Map<string, number>;
}) {
  if (day === null) {
    return <div aria-hidden="true" className="h-12" />;
  }

  const count = counts.get(dateKeyForDay(month, day)) ?? 0;

  return (
    <div
      title={
        count > 0
          ? `${count} logged session${count === 1 ? "" : "s"}`
          : undefined
      }
      className="relative flex h-12 flex-col items-center justify-center rounded-lg bg-background"
    >
      {day}

      {count > 0 && (
        <span className="mt-0.5 rounded bg-[#10B981] px-1 text-[10px] text-[#0F172A]">
          {count} {count === 1 ? "play" : "plays"}
        </span>
      )}
    </div>
  );
}

function PlayCalendar({ plays }: { plays: ApiPlay[] }) {
  const [month, setMonth] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });

  const cells = useMemo(() => makeCalendarCells(month), [month]);
  const counts = useMemo(() => makePlayCounts(plays), [plays]);

  function changeMonth(offset: number) {
    setMonth(new Date(month.getFullYear(), month.getMonth() + offset, 1));
  }

  return (
    <section className={cardClass}>
      <h2 className="mb-2 text-subtle">Calendar</h2>

      <div className="mb-3 flex items-center justify-between gap-2">
        <button
          type="button"
          aria-label="Previous month"
          onClick={() => changeMonth(-1)}
          className="rounded-lg px-3 py-1 hover:bg-primary hover:text-white"
        >
          ‹
        </button>

        <h3 className="text-center font-semibold tracking-wide">
          {month.toLocaleDateString("en-US", {
            month: "long",
            year: "numeric",
          })}
        </h3>

        <button
          type="button"
          aria-label="Next month"
          onClick={() => changeMonth(1)}
          className="rounded-lg px-3 py-1 hover:bg-primary hover:text-white"
        >
          ›
        </button>
      </div>

      <div className="mb-2 grid grid-cols-7 text-center text-xs text-muted">
        {weekdays.map((day) => (
          <div key={day}>{day}</div>
        ))}
      </div>

      <div className="grid grid-cols-7 gap-1 text-center text-sm">
        {cells.map((day, index) => (
          <CalendarCell
            key={`${index}-${day ?? "empty"}`}
            day={day}
            month={month}
            counts={counts}
          />
        ))}
      </div>
    </section>
  );
}

function formatPlayDate(date: string): string {
  const [year, month, day] = date.split("-").map(Number);
  const parsed = new Date(year, month - 1, day);

  if (Number.isNaN(parsed.getTime())) return date;

  return parsed.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function RecentPlayItem({ play }: { play: ApiPlay }) {
  const winnerRecorded = play.players.some((player) => player.is_winner);

  return (
    <Link
      href={`/games/${play.game.bgg_id}`}
      className="mb-2 flex gap-3 rounded-lg bg-background p-3 transition hover:bg-surface-hover"
    >
      <GameCover game={play.game} />

      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{play.game.primary_name}</p>

        <p className="text-xs text-muted">
          {formatPlayDate(play.play_date)}
          {" | "}
          {play.players.length} players
          {play.play_time_minutes != null
            ? ` | ${play.play_time_minutes} min`
            : ""}
        </p>
      </div>

      {winnerRecorded && (
        <span className="text-xs font-semibold text-[#10B981] [html[data-theme=light]_&]:text-emerald-700">
          Winner recorded
        </span>
      )}
    </Link>
  );
}

function RecentPlays({ state }: { state: Loadable<ApiPlay[]> }) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? state.data : state.data.slice(0, 4);

  return (
    <section className={cardClass}>
      <h2 className="mb-3">Recent Plays</h2>

      <StatusMessage
        loading={state.loading}
        error={state.error}
        empty={state.data.length === 0}
        loadingText="Loading your play history..."
        emptyText="No play sessions yet."
      />

      {!state.loading &&
        !state.error &&
        visible.map((play) => <RecentPlayItem key={play.id} play={play} />)}
      {!state.loading && !state.error && (
        <ShowMoreButton
          expanded={expanded}
          total={state.data.length}
          initialVisible={4}
          onToggle={() => setExpanded((value) => !value)}
        />
      )}
    </section>
  );
}

function formatActivityDate(date: string): string {
  const parsed = new Date(date);

  if (Number.isNaN(parsed.getTime())) return "";

  return parsed.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

function activityVerb(item: FeedActivity): string {
  switch (item.type) {
    case "play":
      return "played";
    case "library":
      return item.actor?.is_you
        ? "added to your library"
        : "added to their library";
    case "wishlist":
      return item.actor?.is_you ? "added to your wishlist" : "wishlisted";
  }
}

function FeedActivityItem({ item }: { item: FeedActivity }) {
  const actorName = item.actor?.is_you
    ? "You"
    : item.actor?.display_name || "Player";

  return (
    <article className="mb-2 flex items-center gap-3 rounded-lg bg-background p-2">
      <div
        aria-hidden="true"
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-white font-semibold"
      >
        {actorName.charAt(0).toUpperCase()}
      </div>

      <Link
        href={`/games/${item.game.bgg_id}`}
        aria-label={`View ${item.game.primary_name}`}
      >
        <GameCover game={item.game} />
      </Link>

      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">
          {actorName}
          <span className="ml-2 text-xs font-normal text-muted">
            {formatActivityDate(item.occurred_at)}
          </span>
        </p>

        <p className="text-xs text-muted">
          {activityVerb(item)}{" "}
          <Link
            href={`/games/${item.game.bgg_id}`}
            className="text-link hover:underline"
          >
            {item.game.primary_name}
          </Link>
        </p>
      </div>
    </article>
  );
}

function CommunityFeed({ state }: { state: Loadable<FeedActivity[]> }) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? state.data : state.data.slice(0, 4);

  return (
    <section className={cardClass}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2>Weeple Community Feed</h2>

        <Link
          href="/community"
          className="text-sm font-medium text-link hover:text-link hover:underline"
        >
          View Community →
        </Link>
      </div>

      <StatusMessage
        loading={state.loading}
        error={state.error}
        empty={state.data.length === 0}
        loadingText="Loading community activity..."
        emptyText="No community activity yet. Connect with friends or log a play to get started."
      />

      {!state.loading &&
        !state.error &&
        visible.map((item) => <FeedActivityItem key={item.id} item={item} />)}
      {!state.loading && !state.error && (
        <ShowMoreButton
          expanded={expanded}
          total={state.data.length}
          initialVisible={4}
          onToggle={() => setExpanded((value) => !value)}
        />
      )}
    </section>
  );
}

function FriendItem({ friend }: { friend: Friend }) {
  return (
    <div className="mb-2 flex items-center gap-3 rounded-lg bg-background p-2">
      <div
        aria-hidden="true"
        className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-600 text-white text-sm font-semibold"
      >
        {friend.display_name.charAt(0).toUpperCase() || "?"}
      </div>

      <span className="font-medium">{friend.display_name}</span>
    </div>
  );
}

function Members({ state }: { state: Loadable<Friend[]> }) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? state.data : state.data.slice(0, 4);

  return (
    <section className={cardClass}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2>Members</h2>

        <Link
          href="/community"
          className="text-sm font-medium text-link hover:text-link hover:underline"
        >
          View Weeple →
        </Link>
      </div>

      <StatusMessage
        loading={state.loading}
        error={state.error}
        empty={state.data.length === 0}
        loadingText="Loading friends..."
        emptyText="No friends yet. Visit Weeple to connect with other players."
      />

      {!state.loading &&
        !state.error &&
        visible.map((friend) => (
          <FriendItem key={friend.user_id} friend={friend} />
        ))}
      {!state.loading && !state.error && (
        <ShowMoreButton
          expanded={expanded}
          total={state.data.length}
          initialVisible={4}
          onToggle={() => setExpanded((value) => !value)}
        />
      )}
    </section>
  );
}

export default function Page() {
  const plays = useApiList("/api/v1/plays/", isPlay);
  const feed = useApiList("/api/v1/community/feed/?limit=20", isFeedActivity);
  const friends = useApiList("/api/v1/friends/", isFriend);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <DashboardNavbar />

      <main className="p-4 sm:p-8">
        <h1 className="text-4xl font-extrabold tracking-tight text-foreground">
          Welcome to QuestLog
        </h1>

        <p className="mb-6 text-muted">Your shared activity hub</p>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <RecentlyPlayed state={plays} />
          <PlayCalendar plays={plays.data} />
        </div>

        <div className="mt-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <RecentPlays state={plays} />
          <CommunityFeed state={feed} />
        </div>

        <div className="mt-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <Members state={friends} />

          <div className={cardClass}>
            <RecommendationStrip
              title="Recommended for you"
              initialVisible={4}
              query={{ strategy: "for_you", limit: 12 }}
              emptyMessage="Log a few plays or like some games to get suggestions."
            />
          </div>
        </div>
      </main>
    </div>
  );
}
