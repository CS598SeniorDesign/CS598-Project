import random
from dataclasses import dataclass
from datetime import timedelta

import environ
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from faker import Faker

from analytics.relationship_tags import RelationshipTagService
from catalog.models import BoardGame, Category, Mechanic
from community.models import EventRSVP, FriendRequest, GameEvent
from profiles.models import GameGroup, PlayerTag, Profile
from recommendations.models import RecommendationProfile
from tracking.models import LibraryItem, PlaySession, Rating, SessionPlayer
from tracking.services import PlaySessionDetails, PlaySessionService, SessionPlayerDetails

User = get_user_model()
env = environ.Env()

DEMONSTRATION_USER_EMAIL = "demo@questlog.local"
DEMONSTRATION_USER_PASSWORD = "password123"
DEMONSTRATION_FRIEND_COUNT = 6
MINIMUM_SEEDED_FRIENDS = 2
MAXIMUM_SEEDED_FRIENDS = 3
GROUP_GAME_NIGHT_COUNT = 24
GROUP_GAME_NIGHT_INTERVAL_DAYS = 14
GROUP_FAVOURITE_GAME_COUNT = 4
GROUP_FAVOURITE_GAME_WEIGHTS = (5, 3, 2, 1)


@dataclass(frozen=True)
class RelationshipTagScenario:
    """
    A friend whose games with the demonstration login earn it one relationship tag.

    :param display_name: The friend's display name.
    :param expected_tag: The ``PlayerTag`` type the demonstration login gives this friend.
    :param oldest_game_days_ago: How many days ago their first game was; later games follow every four days.
    :param winners: Who won each game: ``"demo"``, ``"friend"``, ``"both"`` (a cooperative win) or ``"guest"``.
    """

    display_name: str
    expected_tag: str
    oldest_game_days_ago: int
    winners: tuple[str, ...]


# Games 95-115 days ago are neither recent (Regular: last 90 days) nor long ago (Long Time No See: over 120 days).
RELATIONSHIP_TAG_SCENARIOS = (
    RelationshipTagScenario("Morgan", PlayerTag.MORTAL_ENEMY, 115, ("friend", "friend", "friend", "friend", "demo")),
    RelationshipTagScenario("Pat", PlayerTag.PUNCHING_BAG, 115, ("demo", "demo", "demo", "demo", "friend")),
    RelationshipTagScenario("Riley", PlayerTag.RIVAL, 115, ("demo", "friend", "demo", "friend", "demo", "friend")),
    RelationshipTagScenario("Sam", PlayerTag.SIDEKICK, 115, ("both", "both", "both", "both", "both")),
    RelationshipTagScenario("Dana", PlayerTag.DOOMED_DUO, 115, ("guest", "guest", "guest", "guest", "guest")),
    RelationshipTagScenario("Lucy", PlayerTag.LUCKY_CHARM, 115, ("both", "both", "both", "demo", "demo")),
    RelationshipTagScenario("Jordan", PlayerTag.JINX, 115, ("guest", "guest", "guest", "guest", "friend")),
    RelationshipTagScenario("Reese", PlayerTag.REGULAR, 50, ("demo", "friend", "both", "guest", "guest")),
    RelationshipTagScenario("Logan", PlayerTag.LONG_TIME_NO_SEE, 170, ("demo", "demo", "friend", "friend", "guest")),
)

# A handful of real BGG categories and mechanics (ID, name), so recommendations have tags to compare games by.
SEED_CATEGORIES = [(1021, "Economic"), (1030, "Party Game"), (1028, "Puzzle"), (1019, "Wargame"), (1089, "Animals")]
SEED_MECHANICS = [
    (2082, "Worker Placement"),
    (2023, "Cooperative Game"),
    (2002, "Tile Placement"),
    (2891, "Hidden Roles"),
    (2004, "Set Collection"),
    (2008, "Trading"),
]


class Command(BaseCommand):
    """
    Populate the database with fake data.

    Clears all existing User and BoardGame records to prevent collisions, then generates realistic mock records using
    the Faker library.

    Because it deletes every user, it refuses to run unless DEBUG is on, so it cannot wipe a staging or production
    database by accident.
    """

    help = "Seeds the database with synthetic test data for Prototype 1"

    def handle(self, *args, **kwargs):
        """
        Execute the data seeding process.

        :param args: Additional positional arguments.
        :param kwargs: Additional keyword arguments.
        :returns: None
        :raises CommandError: If DEBUG is off.
        """
        if not settings.DEBUG:
            raise CommandError("seed deletes every user and game, so it only runs with DEBUG=True (development).")

        fake = Faker()

        self.stdout.write("Clearing existing records...")
        User.objects.all().delete()
        BoardGame.objects.all().delete()
        # Groups outlive their creator (created_by is set to null), so they are cleared separately.
        GameGroup.objects.all().delete()

        self.stdout.write("Seeding Board Games...")
        categories = [Category.objects.get_or_create(bgg_id=bgg_id, name=name)[0] for bgg_id, name in SEED_CATEGORIES]
        mechanics = [Mechanic.objects.get_or_create(bgg_id=bgg_id, name=name)[0] for bgg_id, name in SEED_MECHANICS]
        games = []
        for _ in range(15):
            game = BoardGame.objects.create(
                bgg_id=fake.unique.random_int(min=1, max=100000),
                primary_name=fake.catch_phrase(),
                description=fake.paragraph(nb_sentences=3),
                year_published=random.randint(1995, 2024),
                bgg_rank=random.randint(1, 500),
                average_rating=round(random.uniform(5.0, 9.0), 3),
                minimum_players=random.randint(1, 3),
                maximum_players=random.randint(4, 8),
                playing_time=random.choice([15, 30, 45, 60, 90, 120, 180]),
                average_weight=round(random.uniform(1.0, 4.5), 3),
                last_synced_at=timezone.now(),
            )
            game.categories.set(random.sample(categories, random.randint(1, 2)))
            game.mechanics.set(random.sample(mechanics, random.randint(1, 3)))
            games.append(game)

        self.stdout.write("Seeding Users, Profiles, and Library Items...")
        seeded_profiles: list[Profile] = []
        for _ in range(10):
            seed_email = fake.unique.email()
            user = User.objects.create_user(email=seed_email, password="password123")
            EmailAddress.objects.create(user=user, email=seed_email, verified=True, primary=True)

            seeded_profiles.append(
                Profile.objects.create(
                    user=user,
                    display_name=fake.first_name(),
                    bio=fake.text(max_nb_chars=100),
                    privacy_level=random.choice([Profile.PUBLIC, Profile.FRIENDS]),
                )
            )
            RecommendationProfile.objects.create(user=user, use_personal_data=random.random() < 0.8)

            user_games = random.sample(games, random.randint(2, 5))
            for game in user_games:
                LibraryItem.objects.create(
                    user=user,
                    game=game,
                    ownership=random.choice([LibraryItem.OWNED, LibraryItem.WISHLISTED]),
                    is_played=random.choice([True, False]),
                )

                Rating.objects.create(
                    user=user,
                    game=game,
                    experience=round(random.uniform(1.0, 5.0), 1),
                    mechanics=round(random.uniform(1.0, 5.0), 1),
                    replayability=round(random.uniform(1.0, 5.0), 1),
                    enjoyment=round(random.uniform(1.0, 5.0), 1),
                )
                self._seed_plays(user, game)

        self.stdout.write("Seeding friendships...")
        self._seed_friendships(seeded_profiles)

        self.stdout.write(f"Seeding demonstration login ({DEMONSTRATION_USER_EMAIL})...")
        demonstration_user = User.objects.create_user(
            email=DEMONSTRATION_USER_EMAIL, password=DEMONSTRATION_USER_PASSWORD
        )
        EmailAddress.objects.create(
            user=demonstration_user, email=DEMONSTRATION_USER_EMAIL, verified=True, primary=True
        )
        demonstration_profile = Profile.objects.create(
            user=demonstration_user, display_name="Demo Player", privacy_level=Profile.PUBLIC
        )
        demonstration_profile.friends.add(
            *random.sample(seeded_profiles, DEMONSTRATION_FRIEND_COUNT)  # NOSONAR (S2245)
        )
        RecommendationProfile.objects.create(user=demonstration_user, use_personal_data=True)

        self.stdout.write("Seeding play sessions for the demonstration login...")
        self._seed_demonstration_play_sessions(fake, demonstration_user, games)

        self.stdout.write("Seeding game groups, events and friend requests for the demonstration login...")
        self._seed_community(demonstration_profile, seeded_profiles, games)

        self.stdout.write("Seeding friends who earn the demonstration login every relationship tag...")
        self._seed_relationship_tag_scenarios(demonstration_profile, games)

        self._seed_superuser()

        self.stdout.write("Assigning relationship tags...")
        RelationshipTagService.refresh_tags_for_users(User.objects.filter(is_active=True))

        self.stdout.write(self.style.SUCCESS("Successfully seeded database with synthetic data!"))

    @staticmethod
    def _seed_relationship_tag_scenarios(demonstration_profile: Profile, games: list[BoardGame]) -> None:
        """
        Add one friend per relationship tag, with a shared play history that earns the demonstration login that tag.

        The sessions are stored directly with fixed outcomes and dates (see ``RELATIONSHIP_TAG_SCENARIOS``), so the
        tags do not depend on the random data seeded elsewhere. Tags are assigned once seeding finishes.

        :param demonstration_profile: The demonstration login's profile.
        :type demonstration_profile: profiles.models.Profile
        :param games: The seeded board games to choose from.
        :type games: list[catalog.models.BoardGame]
        :returns: None
        """
        demonstration_user = demonstration_profile.user
        today = timezone.localdate()

        for scenario in RELATIONSHIP_TAG_SCENARIOS:
            email = f"{scenario.display_name.lower()}@questlog.local"
            friend = User.objects.create_user(email=email, password=DEMONSTRATION_USER_PASSWORD)
            EmailAddress.objects.create(user=friend, email=email, verified=True, primary=True)
            friend_profile = Profile.objects.create(
                user=friend, display_name=scenario.display_name, privacy_level=Profile.PUBLIC
            )
            demonstration_profile.friends.add(friend_profile)

            for index, winner in enumerate(scenario.winners):
                session = PlaySession.objects.create(
                    game=random.choice(games),  # NOSONAR (S2245)
                    created_by=demonstration_user,
                    play_date=today - timedelta(days=scenario.oldest_game_days_ago - index * 4),
                )
                demonstration_won = winner in ("demo", "both")
                friend_won = winner in ("friend", "both")
                SessionPlayer.objects.create(session=session, user=demonstration_user, is_winner=demonstration_won)
                SessionPlayer.objects.create(session=session, user=friend, is_winner=friend_won)
                if winner == "guest":
                    SessionPlayer.objects.create(session=session, guest_name="Guest", is_winner=True)

    @staticmethod
    def _seed_community(demonstration_profile: Profile, profiles: list[Profile], games: list[BoardGame]) -> None:
        """
        Give the demonstration login a game group with some friends, upcoming game nights, and a friend request to
        answer, so every part of the community page has something to show.

        :param demonstration_profile: The demonstration login's profile.
        :type demonstration_profile: profiles.models.Profile
        :param profiles: The other seeded users' profiles.
        :type profiles: list[profiles.models.Profile]
        :param games: The seeded games.
        :type games: list[catalog.models.BoardGame]
        :returns: None
        """
        demonstration_user = demonstration_profile.user
        friends = list(demonstration_profile.friends.select_related("user"))
        group_members = [friend.user for friend in friends[:3]]

        group = GameGroup.objects.create(
            name="Weeknight Gamers", description="Board games every other Thursday.", created_by=demonstration_user
        )
        group.members.add(demonstration_user, *group_members)
        Command._seed_group_play_sessions(group, [demonstration_user, *group_members], games)

        now = timezone.now()
        group_night = GameEvent.objects.create(
            title="Thursday Game Night",
            description="Bring snacks!",
            starts_at=now + timedelta(days=3),
            location="Game Café",
            game=random.choice(games),  # NOSONAR (S2245)
            group=group,
            host=demonstration_user,
        )
        EventRSVP.objects.create(event=group_night, user=demonstration_user, status=EventRSVP.GOING)
        for member, answer in zip(group_members, [EventRSVP.GOING, EventRSVP.MAYBE, EventRSVP.NOT_GOING], strict=False):
            EventRSVP.objects.create(event=group_night, user=member, status=answer)

        if friends:
            host = friends[0].user
            friends_night = GameEvent.objects.create(
                title="Weekend Board Game Marathon", starts_at=now + timedelta(days=10), location="Home", host=host
            )
            EventRSVP.objects.create(event=friends_night, user=host, status=EventRSVP.GOING)

        friend_ids = {friend.pk for friend in friends}
        requester = next((profile for profile in profiles if profile.pk not in friend_ids), None)
        if requester is not None:
            FriendRequest.objects.create(from_user=requester.user, to_user=demonstration_user)

    @staticmethod
    def _seed_group_play_sessions(group: GameGroup, members: list, games: list[BoardGame]) -> None:
        """
        Log a game night for the group every two weeks going back about a year, so its statistics have a leaderboard,
        favourite games and monthly activity to show.

        The group mostly plays a few favourite games. Each night one member may sit out, sometimes the game is played
        twice, and the highest score wins. The first member (the demonstration login) logs every session.

        :param group: The game group the sessions belong to.
        :type group: profiles.models.GameGroup
        :param members: The group's members; the first one logs the sessions.
        :type members: list[users.models.User]
        :param games: The seeded games to choose the group's favourites from.
        :type games: list[catalog.models.BoardGame]
        :returns: None
        """
        favourite_games = random.sample(games, GROUP_FAVOURITE_GAME_COUNT)  # NOSONAR (S2245)
        today = timezone.localdate()

        for night in range(GROUP_GAME_NIGHT_COUNT):
            attendees = list(members)
            if len(attendees) > 2 and random.random() < 0.4:  # NOSONAR (S2245)
                attendees.remove(random.choice(attendees[1:]))  # NOSONAR (S2245)

            session = PlaySession.objects.create(
                game=random.choices(favourite_games, weights=GROUP_FAVOURITE_GAME_WEIGHTS)[0],  # NOSONAR (S2245)
                created_by=members[0],
                group=group,
                play_date=today - timedelta(days=3 + night * GROUP_GAME_NIGHT_INTERVAL_DAYS),
                play_time_minutes=random.randint(45, 180),  # NOSONAR (S2245)
                quantity=random.choice([1, 1, 1, 2]),  # NOSONAR (S2245)
                location="Game Café",
            )

            scores = {attendee: random.randint(20, 120) for attendee in attendees}  # NOSONAR (S2245)
            highest_score = max(scores.values())
            SessionPlayer.objects.bulk_create(
                SessionPlayer(session=session, user=attendee, score=score, is_winner=score == highest_score)
                for attendee, score in scores.items()
            )

    @staticmethod
    def _seed_friendships(profiles: list[Profile]) -> None:
        """
        Give every seeded user a few friends among the other seeded users.

        Friendships are mutual, so most users end up with more friends than they were given here.

        :param profiles: The seeded users' profiles.
        :type profiles: list[profiles.models.Profile]
        :returns: None
        """
        for profile in profiles:
            others = [other for other in profiles if other != profile]
            friend_count = random.randint(MINIMUM_SEEDED_FRIENDS, MAXIMUM_SEEDED_FRIENDS)  # NOSONAR (S2245)
            profile.friends.add(*random.sample(others, friend_count))  # NOSONAR (S2245)

    def _seed_demonstration_play_sessions(self, fake: Faker, demonstration_user, games: list[BoardGame]) -> None:
        """
        Create fake play sessions.

        Each session includes the demonstration user, two of their friends, and one guest; the highest score wins.
        The companions are friends so they can be added whatever their privacy setting.

        :param fake: The Faker instance used for guest names.
        :type fake: faker.Faker
        :param demonstration_user: The demonstration login that logs and plays in every session.
        :type demonstration_user: users.models.User
        :param games: The seeded board games to choose from.
        :type games: list[catalog.models.BoardGame]
        :returns: None
        """
        companions = list(User.objects.filter(profile__friends__user=demonstration_user)[:2])
        registered_players = [demonstration_user, *companions]

        for session_number in range(1, 6):
            scores = [random.randint(20, 120) for _ in range(len(registered_players) + 1)]  # NOSONAR (S2245)
            highest_score = max(scores)

            players = [
                SessionPlayerDetails(user=user, score=score, is_winner=score == highest_score)
                for user, score in zip(registered_players, scores, strict=False)
            ]

            players.append(
                SessionPlayerDetails(
                    guest_name=fake.first_name(), score=scores[-1], is_winner=scores[-1] == highest_score
                )
            )

            PlaySessionService.create_session(
                demonstration_user,
                PlaySessionDetails(
                    game=random.choice(games),  # NOSONAR (S2245)
                    play_date=timezone.localdate() - timedelta(days=session_number * 3),
                    play_time_minutes=random.randint(30, 150),  # NOSONAR (S2245)
                    location=random.choice(["Home", "Game Café", "Friend's place"]),  # NOSONAR (S2245)
                ),
                players,
            )

    @staticmethod
    def _seed_plays(user, game):
        """
        Log a few sessions of a game for a user over the past year, so play-based recommendations have data.

        :param user: The player.
        :param game: The game played.
        :returns: None
        """
        today = timezone.localdate()
        for _ in range(random.randint(0, 4)):
            session = PlaySession.objects.create(
                game=game, created_by=user, play_date=today - timedelta(days=random.randint(0, 365))
            )
            won = random.random() < 0.5
            SessionPlayer.objects.create(session=session, user=user, is_winner=won)
            SessionPlayer.objects.create(session=session, guest_name="Guest Rival", is_winner=not won)

    def _seed_superuser(self) -> None:
        """
        Create a superuser from the DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD environment variables.

        Seeding deletes every user, so recreating the superuser here keeps each developer's admin login across reseeds.
        The credentials come from the environment rather than this file so that no known admin password is committed.
        These are the same variables Django's ``createsuperuser --noinput`` reads. Skipped when either is unset.

        :returns: None
        """
        superuser_email = env.str("DJANGO_SUPERUSER_EMAIL", default="")
        superuser_password = env.str("DJANGO_SUPERUSER_PASSWORD", default="")

        if not superuser_email or not superuser_password:
            self.stdout.write(
                "Skipping superuser: set DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD to create one."
            )
            return

        self.stdout.write(f"Seeding superuser ({superuser_email})...")
        superuser = User.objects.create_superuser(email=superuser_email, password=superuser_password)
        # A verified address is required to log in through allauth (the frontend and Bruno), not just the admin site.
        EmailAddress.objects.create(user=superuser, email=superuser.email, verified=True, primary=True)
        Profile.objects.create(user=superuser, display_name="Admin")
