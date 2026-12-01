"""
Small operations the live test asks of the real backend (create a person, move a deadline, read the real emails...).
Each prints one line of JSON. Runs with the backend's own Python and the live settings.
"""
import argparse
import email
import glob
import json
import os
import re
from datetime import timedelta
from email import policy

import django

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.utils import timezone  # noqa: E402

User = get_user_model()


def emit(value):
    print(json.dumps(value, default=str))


def create_user(args):
    user = User.objects.create_user(
        username=args.email.split('@')[0] + str(User.objects.count()), email=args.email, password=args.password,
        first_name=args.first_name, role=args.role, branch='CSE', year=2, phone_number=args.phone or None,
    )
    extra = {}
    if args.complete:
        extra.update(last_name=args.last_name or 'Tester', roll_number=f'LIVE{user.pk:06d}', other_college_name='SRKR Engineering College', phone_number=args.phone or '9000000000')
    elif args.last_name:
        extra['last_name'] = args.last_name
    if args.club_id:
        extra['club_id'] = args.club_id
    if extra:
        for key, value in extra.items():
            setattr(user, key, value)
        user.save()
    if args.verified:
        user.email_verified_at = timezone.now()
        user.save(update_fields=['email_verified_at'])
    if args.staff:
        user.is_staff = True
        user.save(update_fields=['is_staff'])
    emit({'id': user.pk})


def set_verification(args):
    """Put a person into one email state: verified, unverified (still in the grace period), overdue or disputed."""
    now = timezone.now()
    fields = {
        'verified': dict(email_verified_at=now, email_disputed_at=None),
        'unverified': dict(email_verified_at=None, email_disputed_at=None, email_verify_deadline=now + timedelta(days=5)),
        'overdue': dict(email_verified_at=None, email_disputed_at=None, email_verify_deadline=now - timedelta(days=2)),
        'disputed': dict(email_verified_at=None, email_disputed_at=now, email_verify_deadline=now + timedelta(days=5)),
    }[args.state]
    User.objects.filter(email__iexact=args.email).update(**fields)
    emit({'ok': True})


def user_state(args):
    user = User.objects.filter(email__iexact=args.email).first()
    if user is None:
        emit(None)
        return
    emit({
        'club_id': user.club_id, 'role': user.role, 'membership_status': user.membership_status, 'verified': bool(user.email_verified_at),
        'days_left': round((user.email_verify_deadline - timezone.now()).total_seconds() / 86400, 1) if user.email_verify_deadline else None,
    })


def club_id_state(args):
    from apps.accounts.models import ClubIdEvent, ClubIdReservation
    holder = User.objects.filter(club_id__iexact=args.club_id).first()
    reservation = ClubIdReservation.objects.filter(club_id__iexact=args.club_id).order_by('-id').first()
    emit({
        'holder': holder.email if holder else None, 'reservation': {'email': reservation.reserved_for_email, 'status': reservation.status} if reservation else None,
        'events': list(ClubIdEvent.objects.filter(club_id__iexact=args.club_id).order_by('id').values_list('kind', flat=True)),
    })


def make_sheet(args):
    """Write a real .xlsx with two sheets (the second is the one with the data) for the past-member upload."""
    import openpyxl
    rows = json.loads(args.rows)
    book = openpyxl.Workbook()
    notes = book.active
    notes.title = 'Notes'
    notes.append(['Old register', 'ignore this sheet'])
    sheet = book.create_sheet('2023 members')
    sheet.append(['Student Name', 'E-mail', 'Affiliate ID', 'Remarks'])
    for row in rows:
        sheet.append(row + [''])
    book.save(args.path)
    emit({'path': args.path, 'rows': len(rows)})


def set_deadline(args):
    User.objects.filter(email__iexact=args.email).update(email_verify_deadline=timezone.now() + timedelta(days=args.days))
    emit({'ok': True})


def get_user(args):
    user = User.objects.filter(email__iexact=args.email).first()
    if user is None:
        emit(None)
        return
    emit({
        'id': user.pk, 'email': user.email, 'verified': bool(user.email_verified_at), 'active': user.is_active,
        'days_left': round((user.email_verify_deadline - timezone.now()).total_seconds() / 86400, 2) if user.email_verify_deadline else None,
        'disputed': bool(user.email_disputed_at),
    })


def count_users(args):
    emit({'count': User.objects.filter(email__iexact=args.email).count()})


def make_form(args):
    from apps.forms.models import FieldType, Form, FormField, FormStatus
    form, _ = Form.objects.get_or_create(slug=args.slug, defaults={'title': 'Live Form', 'status': FormStatus.PUBLISHED, 'allow_multiple_responses': True, 'max_responses_per_user': 50})
    if not form.fields.exists():
        FormField.objects.create(form=form, label='Full name', type=FieldType.TEXT, is_required=True, order=1)
    emit({'id': form.pk})


def count_responses(args):
    from apps.forms.models import Response
    emit({'count': Response.objects.filter(form__slug=args.slug, user__email__iexact=args.email).count()})


def make_upload_form(args):
    from apps.forms.models import FieldType, Form, FormField, FormStatus
    form, _ = Form.objects.get_or_create(slug=args.slug, defaults={'title': 'Upload Form', 'status': FormStatus.PUBLISHED, 'allow_multiple_responses': True, 'max_responses_per_user': 50})
    if not form.fields.exists():
        FormField.objects.create(form=form, label='Full name', type=FieldType.TEXT, is_required=True, order=1)
        FormField.objects.create(form=form, label='Photo', type=FieldType.FILE, is_required=True, order=2)
        FormField.objects.create(form=form, label='Documents', type=FieldType.MULTI_FILE, order=3, validation_rules={'maxFiles': 2, 'maxFileSizeMB': 1})
    emit({'id': form.pk, 'fields': {f.label: f.pk for f in form.fields.all()}})


def uploads(args):
    from apps.forms.models import FormUpload
    rows = FormUpload.objects.filter(form__slug=args.slug).order_by('created_at')
    emit([{'id': str(u.pk), 'name': u.original_name, 'state': u.state, 'size': u.size, 'key': u.key, 'response': u.response_id} for u in rows])


def object_exists(args):
    import boto3
    from django.conf import settings
    s3 = boto3.client('s3', region_name=settings.FORM_UPLOAD_REGION, endpoint_url=settings.FORM_UPLOAD_ENDPOINT_URL)
    try:
        head = s3.head_object(Bucket=settings.FORM_UPLOAD_BUCKET, Key=args.key)
        emit({'exists': True, 'size': head['ContentLength']})
    except Exception:  # noqa: BLE001
        emit({'exists': False})


def stale_drafts(args):
    from apps.forms.models import Form, ResponseDraft
    form = Form.objects.get(slug=args.slug)
    made = 0
    for number in range(args.count):
        person = User.objects.create_user(username=f'stale{number}-{User.objects.count()}', email=f'stale{number}.{User.objects.count()}@example.org', password='x')
        draft = ResponseDraft.objects.create(form=form, user=person, answers={})
        ResponseDraft.objects.filter(pk=draft.pk).update(updated_at=timezone.now() - timedelta(days=45))
        made += 1
    emit({'made': made, 'remaining': ResponseDraft.objects.filter(updated_at__lt=timezone.now() - timedelta(days=30)).count()})


def make_idea_hackathon(args):
    """A live hackathon with the idea phase on, a registered team led by args.leader, and a judge."""
    from datetime import timedelta
    from apps.hackathons.models import Hackathon, HackathonStaff, Team, TeamMember
    now = timezone.now()
    hack, _ = Hackathon.objects.get_or_create(slug=args.slug, defaults=dict(
        title='Idea Storm', theme='t', description='d', start_date=now + timedelta(days=20), end_date=now + timedelta(days=21),
        status='LIVE', min_team_size=1, max_team_size=3, features={'ideas': True, 'judging': True},
        mode='HYBRID', venue='SRKR Engineering College', tags=['AI', 'App development', 'IOT'],
        idea_deadline=now + timedelta(days=10), idea_review_required=True,
    ))
    leader = User.objects.get(email__iexact=args.leader)
    team, _ = Team.objects.get_or_create(hackathon=hack, name='Bin Busters', defaults=dict(leader=leader, status='REGISTERED'))
    TeamMember.objects.get_or_create(team=team, user=leader, defaults=dict(role='LEADER'))
    if args.judge:
        HackathonStaff.objects.get_or_create(hackathon=hack, user=User.objects.get(email__iexact=args.judge), defaults=dict(role='JUDGE', permissions=[]))
    emit({'id': hack.pk, 'team': team.pk})


def make_project_hackathon(args):
    """A live hackathon with the project phase on (no idea gate), a registered team led by args.leader, and a judge."""
    from datetime import timedelta
    from apps.hackathons.models import Hackathon, HackathonStaff, Submission, Team, TeamMember
    now = timezone.now()
    hack, _ = Hackathon.objects.get_or_create(slug=args.slug, defaults=dict(
        title='Build Week', theme='t', description='d', start_date=now + timedelta(days=2), end_date=now + timedelta(days=3),
        status='LIVE', min_team_size=1, max_team_size=3, features={'submissions': True, 'judging': True},
        mode='HYBRID', venue='SRKR Engineering College', submission_deadline=now + timedelta(days=10),
    ))
    leader = User.objects.get(email__iexact=args.leader)
    team, _ = Team.objects.get_or_create(hackathon=hack, name='Code Owls', defaults=dict(leader=leader, status='REGISTERED'))
    if team.leader_id != leader.pk:   # the database outlives a run: this run's leader leads the team, from a clean slate
        team.leader = leader
        team.save(update_fields=['leader'])
        team.memberships.exclude(user=leader).delete()
        Submission.objects.filter(team=team).delete()
    TeamMember.objects.get_or_create(team=team, user=leader, defaults=dict(role='LEADER'))
    if args.judge:
        HackathonStaff.objects.get_or_create(hackathon=hack, user=User.objects.get(email__iexact=args.judge), defaults=dict(role='JUDGE', permissions=[]))
    emit({'id': hack.pk, 'team': team.pk})


def project_state(args):
    from apps.hackathons.models import Submission
    sub = Submission.objects.filter(team__hackathon__slug=args.slug).first()
    if sub is None:
        emit(None)
        return
    emit({'id': sub.pk, 'title': sub.project_title, 'repo': sub.repo_url, 'demo': sub.demo_url, 'video': sub.video_url, 'slides': sub.slides_url,
          'tech': sub.tech_stack, 'description': sub.description})


def make_listing_hackathon(args):
    """A live hackathon for the public list, with the description given on the command line (how the card shows it)."""
    from datetime import timedelta
    from apps.hackathons.models import Hackathon
    now = timezone.now()
    Hackathon.objects.update_or_create(slug=args.slug, defaults=dict(
        title=args.title, theme=args.theme, description=args.description, prize_pool=args.prize,
        start_date=now + timedelta(days=args.start_days), end_date=now + timedelta(days=args.start_days + 1),
        status='LIVE', min_team_size=1, max_team_size=3,
    ))
    emit({'ok': True})


def idea_state(args):
    from apps.hackathons.models import IdeaSubmission
    idea = IdeaSubmission.objects.filter(team__hackathon__slug=args.slug).select_related('deck_file', 'payment_proof').first()
    if idea is None:
        emit(None)
        return
    emit({
        'id': idea.pk, 'status': idea.status, 'linkedin': idea.linkedin_url, 'txn': idea.transaction_id,
        'deck': idea.deck_file and {'name': idea.deck_file.original_name, 'state': idea.deck_file.state, 'key': idea.deck_file.key},
        'payment': idea.payment_proof and {'name': idea.payment_proof.original_name, 'state': idea.payment_proof.state, 'key': idea.payment_proof.key},
    })


def user_profile(args):
    user = User.objects.filter(email__iexact=args.email).select_related('college').first()
    if user is None:
        emit(None)
        return
    emit({
        'id': user.pk, 'role': user.role, 'year': user.year, 'branch': user.branch, 'club_id': user.club_id, 'roll': user.roll_number,
        'phone': user.phone_number, 'college': user.college.name if user.college_id else None, 'other_college': user.other_college_name,
        'first_name': user.first_name, 'last_name': user.last_name,
    })


def make_finder_hackathon(args):
    """A live hackathon with the team finder on, and a FORMING team led by args.leader that is looking for people."""
    from datetime import timedelta
    from apps.hackathons.models import Hackathon, Round, Team, TeamMember
    now = timezone.now()
    hack, _ = Hackathon.objects.get_or_create(slug=args.slug, defaults=dict(
        title='Finder Fest', theme='t', description='d', start_date=now + timedelta(days=20), end_date=now + timedelta(days=21),
        status='LIVE', min_team_size=2, max_team_size=3, features={'team_finder': True},
    ))
    leader = User.objects.get(email__iexact=args.leader)
    team, _ = Team.objects.get_or_create(hackathon=hack, name='Open Door', defaults=dict(leader=leader, status='FORMING', looking_for_members=True, looking_for='a designer'))
    TeamMember.objects.get_or_create(team=team, user=leader, defaults=dict(role='LEADER'))
    for number in range(1, args.rounds + 1):
        Round.objects.get_or_create(hackathon=hack, order=number, defaults=dict(name=f'Round {number}', kind='GENERAL'))
    emit({'id': hack.pk, 'team': team.pk})


def team_state(args):
    from apps.hackathons.models import Round, Team, TeamJoinRequest
    team = Team.objects.filter(hackathon__slug=args.slug, name='Open Door').first()
    emit({
        'members': sorted(m.user.email for m in team.memberships.select_related('user')) if team else [],
        'status': team.status if team else None,
        'requests': list(TeamJoinRequest.objects.filter(hackathon__slug=args.slug).order_by('id').values_list('status', flat=True)),
        'rounds': list(Round.objects.filter(hackathon__slug=args.slug).order_by('order').values_list('name', flat=True)),
    })


def mailbox(args):
    """Every email written so far, newest last: recipients, subject and the links found in the plain-text body."""
    messages = []
    for path in sorted(glob.glob(os.path.join(os.environ['LIVE_E2E_MAIL_DIR'], '*.log')), key=os.path.getmtime):
        with open(path, 'rb') as handle:
            raw = handle.read()
        # The file backend appends one or more messages separated by a dashed line.
        for chunk in re.split(rb'\r?\n-{79}\r?\n', raw):
            if not chunk.strip():
                continue
            message = email.message_from_bytes(chunk.strip(), policy=policy.default)
            body = message.get_body(preferencelist=('plain',))
            text = body.get_content() if body else ''
            messages.append({
                'to': [a.strip() for a in str(message['To']).split(',')], 'subject': str(message['Subject']),
                'verify': (re.search(r'https?://\S+/account/verify-email\?token=[\w-]+', text) or [None])[0],
                'dispute': (re.search(r'https?://\S+/account/verify-email/not-me\?token=[\w-]+', text) or [None])[0],
                'text': text,
            })
    emit(messages)


def clear_mailbox(args):
    for path in glob.glob(os.path.join(os.environ['LIVE_E2E_MAIL_DIR'], '*.log')):
        os.remove(path)
    emit({'ok': True})


def clear_cache(args):
    from django.core.cache import cache
    cache.clear()
    emit({'ok': True})


def make_payment_hackathon(args):
    """A live hackathon where the fee is paid when the team is created (or at another stage), with the club's contacts."""
    from apps.hackathons.models import Hackathon
    now = timezone.now()
    hack, _ = Hackathon.objects.get_or_create(slug=args.slug, defaults=dict(
        title=args.title, theme='Pay to play', description='d', start_date=now + timedelta(days=20), end_date=now + timedelta(days=21),
        status='LIVE', min_team_size=args.min_team_size, max_team_size=3, features={'ideas': True}, mode='HYBRID', venue='SRKR Engineering College',
        max_teams=args.max_teams or None, waitlist_enabled=args.waitlist, payment_stage=args.stage, idea_fee_amount=0 if args.stage == 'NONE' else args.fee,
        idea_payment_note='Pay to UPI: club@upi and keep the screenshot.', idea_deadline=now + timedelta(days=10),
        contacts=[{'name': 'Ravi Kumar', 'role': 'Club lead', 'email': 'ravi@club.org', 'phone': '+91 90000 11111'}],
    ))
    emit({'id': hack.pk})


def fill_seats(args):
    """Give a hackathon n registered teams, so a seat limit can be reached."""
    from apps.hackathons.models import Hackathon, Team, TeamMember
    hack = Hackathon.objects.get(slug=args.slug)
    for number in range(args.count):
        leader = User.objects.create_user(username=f'filler{number}-{User.objects.count()}', email=f'filler{number}.{User.objects.count()}@example.org', password='x', branch='CSE', year=2)
        team = Team.objects.create(hackathon=hack, name=f'Seat holder {number + 1}', leader=leader, status='REGISTERED')
        TeamMember.objects.create(team=team, hackathon=hack, user=leader, role='LEADER')
    emit({'made': args.count})


def payments_state(args):
    """Every payment of a hackathon as the database holds it, and how many seats are taken."""
    from apps.hackathons.models import Hackathon
    from apps.hackathons import registration
    hack = Hackathon.objects.get(slug=args.slug)
    rows = []
    for payment in hack.team_payments.select_related('team', 'reviewed_by').order_by('id'):
        rows.append({
            'team': payment.team_name, 'team_exists': payment.team_id is not None, 'team_status': payment.team.status if payment.team_id else None,
            'waitlisted': payment.team.is_waitlisted if payment.team_id else None, 'status': payment.status, 'reason': payment.reason, 'amount': payment.amount,
            'txn': payment.transaction_id, 'leader_email': payment.leader_email, 'reviewed_by': payment.reviewed_by.email if payment.reviewed_by_id else None,
            'screenshot': payment.screenshot.state if payment.screenshot_id else None, 'reminded': payment.organizer_reminded_at is not None,
        })
    emit({'payments': rows, 'placed_teams': registration.placed_teams(hack).count(), 'teams': hack.teams.count()})


def team_status(args):
    from apps.hackathons.models import Team
    team = Team.objects.filter(hackathon__slug=args.slug, name=args.name).first()
    emit({'exists': team is not None, 'status': team.status if team else None, 'waitlisted': team.is_waitlisted if team else None,
          'members': team.memberships.count() if team else 0})


def notifications(args):
    from apps.notifications.models import Notification
    rows = Notification.objects.filter(recipient__email__iexact=args.email).order_by('id')
    emit([{'title': n.title, 'message': n.message} for n in rows])


def age_payments(args):
    from apps.hackathons.models import TeamPayment
    TeamPayment.objects.filter(hackathon__slug=args.slug).update(created_at=timezone.now() - timedelta(hours=args.hours))
    emit({'ok': True})


def run_reminders(args):
    from apps.hackathons import payments
    emit({'mentioned': payments.remind_organizers()})


def make_event(args):
    """A one-click event starting `--start-hours` from now (negative: already started), with attendance scanning when asked."""
    from datetime import timedelta
    from apps.attendance.services import generate_sessions
    from apps.events.models import Event
    from apps.events.quick_registration import apply_quick_registration
    from apps.forms.models import Form
    start = timezone.now() + timedelta(hours=args.start_hours)
    event = Event.objects.create(
        title=args.title, slug=args.slug, description=f'{args.title} for the live run.', category='Workshop', venue='Seminar Hall',
        start_time=start, end_time=start + timedelta(hours=args.duration_hours), capacity=args.capacity,
        poster_image=args.poster or None, status=args.status,
    )
    form = apply_quick_registration(event, ['full_name', 'email'])
    if args.attendance:
        Form.objects.filter(pk=form.pk).update(attendance_enabled=True, attendance_start_date=start.date(), attendance_days=1, attendance_sessions_per_day=1)
        form.refresh_from_db()
        generate_sessions(form)
    event.registration_form = form
    event.save()
    if args.released:
        Event.objects.filter(pk=event.pk).update(certificates_released=True)
    emit({'form': form.slug})


def register_event(args):
    """Register a person for an event as if they had registered `--days-ago` days ago; `--scanned` also checks them in."""
    from datetime import timedelta
    from apps.attendance.models import AttendanceBadge, AttendanceRecord, AttendanceSession
    from apps.events.models import Event
    from apps.forms.models import Form, FormStatus, Response
    event = Event.objects.get(slug=args.slug)
    form = event.registration_form
    response = Response.objects.create(form=form, user=User.objects.get(email__iexact=args.email))
    Response.objects.filter(pk=response.pk).update(submitted_at=timezone.now() - timedelta(days=args.days_ago))
    if form.attendance_enabled:
        badge = AttendanceBadge.objects.create(response=response)
        if args.scanned:
            AttendanceRecord.objects.create(badge=badge, session=AttendanceSession.objects.filter(form=form).first())
    if form.max_total_responses is not None and Response.objects.filter(form=form, is_test_submission=False).count() >= form.max_total_responses:
        Form.objects.filter(pk=form.pk).update(status=FormStatus.CLOSED)  # what the last registration does
    emit({'ok': True})


def event_state(args):
    from apps.events.models import Event, EventFeedback
    from apps.forms.models import Response
    event = Event.objects.get(slug=args.slug)
    form = event.registration_form
    emit({
        'form_status': form.status, 'registrations': Response.objects.filter(form=form, is_test_submission=False).count(),
        'feedback': EventFeedback.objects.filter(event=event).count(), 'released': event.certificates_released,
    })


def send_event_reminders(args):
    from apps.events import reminders
    emit(reminders.send_due())


def set_reminder_emails(args):
    from apps.notifications import preferences
    preferences.set_event_reminder_emails(User.objects.get(email__iexact=args.email), args.enabled == 'on')
    emit({'ok': True})


def make_team_hackathon(args):
    """A live hackathon with one registered team whose only member (and leader) is the person given."""
    from apps.hackathons.models import Hackathon
    from apps.hackathons.tests.helpers import make_team
    now = timezone.now()
    hack, _ = Hackathon.objects.get_or_create(slug=args.slug, defaults=dict(
        title=args.title, theme='Withdraw', description='d', start_date=now + timedelta(days=args.start_days),
        end_date=now + timedelta(days=args.start_days + 1), status='LIVE', min_team_size=1, max_team_size=3,
    ))
    leader = User.objects.get(email__iexact=args.email)
    team = make_team(hack, leader, name=args.team)
    emit({'team': team.pk})


def make_step_details_hackathon(args):
    """A hackathon whose team Alpha (leader and a member from the host college, one member from another college) was
    shortlisted in a published round and owes the Phase 2 fee, which asks nothing about the members yet."""
    from apps.hackathons.models import EntryStatus, Hackathon, PaymentStep, Round, RoundEntry
    from apps.hackathons.tests.helpers import make_team
    now = timezone.now()
    hack, _ = Hackathon.objects.get_or_create(slug=args.slug, defaults=dict(
        title='Details Fest', theme='Phase 2', description='d', start_date=now + timedelta(days=20),
        end_date=now + timedelta(days=21), status='LIVE', min_team_size=1, max_team_size=4,
    ))
    leader, inside, outside = (User.objects.get(email__iexact=email) for email in (args.leader, args.inside, args.outside))
    User.objects.filter(pk=outside.pk).update(other_college_name='Vishnu Institute of Technology')
    team = make_team(hack, leader, inside, outside, name='Alpha')
    round_obj = Round.objects.create(hackathon=hack, order=1, name='Idea review', results_published=True)
    RoundEntry.objects.create(round=round_obj, team=team, status=EntryStatus.SHORTLISTED)
    step = PaymentStep.objects.create(hackathon=hack, round=round_obj, name='Phase 2 fee', fee_per_person=300, affiliate_fee_per_person=150, payment_note='UPI: club@upi')
    emit({'team': team.pk, 'step': step.pk})


def add_step_payment(args):
    """The leader's Phase 2 payment, as if submitted (no screenshot: the S3 stand-in is not needed)."""
    from apps.hackathons import payment_steps
    from apps.hackathons.models import PaymentStep, StepPayment, Team
    step = PaymentStep.objects.get(hackathon__slug=args.slug)
    team = Team.objects.get(hackathon__slug=args.slug, name='Alpha')
    owed = payment_steps.quote(step, team)
    payment = StepPayment.objects.create(step=step, hackathon=step.hackathon, team=team, submitted_by=team.leader, amount=owed['total'],
                                         breakdown=owed['members'], transaction_id=args.reference)
    emit({'payment': payment.pk})


def step_details_state(args):
    from apps.hackathons.models import PaymentStep, StepPayment, StepTeamDetails
    step = PaymentStep.objects.get(hackathon__slug=args.slug)
    row = StepTeamDetails.objects.filter(step=step).first()
    by_email = {str(m.user_id): m.user.email for m in step.hackathon.memberships.select_related('user')}
    payment = StepPayment.objects.filter(step=step).order_by('-id').first()
    emit({
        'config': step.member_details, 'host_college': step.hackathon.host_college,
        'answers': {by_email[uid]: answers for uid, answers in (row.answers if row else {}).items()},
        'payment': payment.status if payment else None,
    })


def team_status_of(args):
    from apps.hackathons.models import Team, WithdrawalRequest
    team = Team.objects.get(hackathon__slug=args.slug, name=args.team)
    emit({'status': team.status, 'requests': WithdrawalRequest.objects.filter(team=team).count()})


def staff_user(args):
    """Give someone the teams permission on a hackathon (an organizer who reviews payments)."""
    from apps.hackathons.models import Hackathon, HackathonStaff
    HackathonStaff.objects.get_or_create(
        hackathon=Hackathon.objects.get(slug=args.slug), user=User.objects.get(email__iexact=args.email),
        defaults=dict(role='ORGANIZER', permissions=['teams', 'settings']),
    )
    emit({'ok': True})


def list_seeker(args):
    """List a person in the team finder, as if they had done it `days` days ago."""
    from apps.hackathons.models import Hackathon, TeamSeeker
    seeker, _ = TeamSeeker.objects.update_or_create(
        hackathon=Hackathon.objects.get(slug=args.slug), user=User.objects.get(email__iexact=args.email),
        defaults=dict(skills=args.skills, note=args.note, is_active=True),
    )
    TeamSeeker.objects.filter(pk=seeker.pk).update(created_at=timezone.now() - timedelta(days=args.days))
    emit({'id': seeker.pk})


def ask_to_join(args):
    """A person's request to the team named Open Door, sent `hours` hours ago and still waiting."""
    from apps.hackathons.models import Team, TeamJoinRequest
    team = Team.objects.get(hackathon__slug=args.slug, name='Open Door')
    join = TeamJoinRequest.objects.create(hackathon=team.hackathon, team=team, user=User.objects.get(email__iexact=args.email), message=args.message)
    TeamJoinRequest.objects.filter(pk=join.pk).update(created_at=timezone.now() - timedelta(hours=args.hours))
    emit({'id': join.pk})


def finder_state(args):
    from apps.hackathons.models import Team, TeamJoinRequest, TeamSeeker
    team = Team.objects.filter(hackathon__slug=args.slug, name='Open Door').first()
    emit({
        'members': sorted(m.user.email for m in team.memberships.select_related('user')) if team else [],
        'status': team.status if team else None,
        'recruiting': team.looking_for_members if team else None,
        'seekers': {s.user.email: {'active': s.is_active, 'skills': s.skills, 'note': s.note} for s in TeamSeeker.objects.filter(hackathon__slug=args.slug).select_related('user')},
        'requests': {r.user.email: r.status for r in TeamJoinRequest.objects.filter(hackathon__slug=args.slug).select_related('user')},
    })


def celebrations_of(args):
    from apps.celebrations.models import Celebration
    rows = Celebration.objects.filter(user__email__iexact=args.email).order_by('id')
    emit([{'kind': c.kind, 'size': c.size, 'title': c.title, 'seen': c.seen_at is not None, 'key': c.key} for c in rows])


def award_celebration(args):
    """Raise a celebration by hand, to line several up at once."""
    from apps.celebrations import services
    context = dict(pair.split('=', 1) for pair in args.context)
    made = services.award(User.objects.get(email__iexact=args.email), args.kind, args.key, link_url=args.link or '', **context)
    emit({'made': made is not None})


def expire_celebrations(args):
    from apps.celebrations.models import Celebration
    Celebration.objects.filter(user__email__iexact=args.email).update(expires_at=timezone.now() - timedelta(days=1))
    emit({'ok': True})


def shortlist(args):
    """A round with the given teams shortlisted and others not, published, as an organizer would."""
    from apps.hackathons.models import EntryStatus, Hackathon, Round, RoundEntry, Team
    from apps.hackathons.services import RoundService
    hack = Hackathon.objects.get(slug=args.slug)
    admin = User.objects.filter(role='ADMIN').first()
    round_obj, _ = Round.objects.get_or_create(hackathon=hack, order=1, defaults=dict(name='Round 1', kind='GENERAL'))
    for name, status in [(n, EntryStatus.SHORTLISTED) for n in args.team] + [(n, EntryStatus.REJECTED) for n in args.reject]:
        team = Team.objects.get(hackathon=hack, name=name)
        RoundEntry.objects.update_or_create(round=round_obj, team=team, defaults={'status': status})
    if not round_obj.results_published:
        RoundService.publish_results(round_obj, admin)
    emit({'round': round_obj.pk})


def make_winner(args):
    from apps.hackathons.models import Hackathon, HackathonWinner, Team
    from apps.hackathons.judging import ResultsService
    hack = Hackathon.objects.get(slug=args.slug)
    HackathonWinner.objects.get_or_create(hackathon=hack, team=Team.objects.get(hackathon=hack, name=args.team), title=args.title, defaults={'rank': 1})
    ResultsService.publish(hack, User.objects.filter(role='ADMIN').first())
    emit({'ok': True})


# ---- Organizer Overview ------------------------------------------------------------------------------------------------

_STAGE_DAYS = {
    # registration opens, closes, ideas due, event starts, event ends (days from now)
    'registration': (-7, 5, 9, 14, 15),
    'ideas': (-20, -3, 2, 10, 11),
    'selection': (-30, -10, -5, 4, 5),
    'results': (-40, -25, -20, -4, -3),
}


def _stage_dates(stage):
    now = timezone.now()
    if stage == 'event':
        return dict(
            registration_opens_at=now - timedelta(days=20), registration_closes_at=now - timedelta(days=6), idea_deadline=now - timedelta(days=8),
            start_date=now - timedelta(hours=3), end_date=now + timedelta(hours=20),
            check_in_opens_at=now - timedelta(hours=2), check_in_closes_at=now + timedelta(hours=10),
        )
    opens, closes, ideas, start, end = _STAGE_DAYS[stage]
    return dict(
        registration_opens_at=now + timedelta(days=opens), registration_closes_at=now + timedelta(days=closes), idea_deadline=now + timedelta(days=ideas),
        start_date=now + timedelta(days=start), end_date=now + timedelta(days=end), check_in_opens_at=None, check_in_closes_at=None,
    )


def _people(count, tag):
    made = []
    for number in range(count):
        key = f'{tag}{number}-{User.objects.count()}'
        made.append(User.objects.create_user(username=key, email=f'{key}@example.org', password='x', branch='CSE', year=3, first_name=tag.title(), last_name=str(number)))
    return made


def _fill_teams(hack, count, status, first_day, spread, tag, members=2):
    """`count` teams with `members` people each, joined on days spread over `spread` days from first_day."""
    from apps.hackathons.models import Team, TeamMember
    for number in range(count):
        people = _people(members, f'{tag}{number}x')
        team = Team.objects.create(hackathon=hack, name=f'{tag.title()} team {number + 1}', leader=people[0], status=status)
        joined = first_day + timedelta(days=(number * spread) // max(count, 1), hours=2)
        Team.objects.filter(pk=team.pk).update(created_at=joined)
        for index, person in enumerate(people):
            member = TeamMember.objects.create(team=team, hackathon=hack, user=person, role='LEADER' if index == 0 else 'MEMBER')
            TeamMember.objects.filter(pk=member.pk).update(joined_at=joined)


def make_overview_hackathon(args):
    """A hackathon in a given stage with registered and forming teams spread over time, optional fees, limits and an earlier edition."""
    from apps.hackathons.models import Hackathon
    if Hackathon.objects.filter(slug=args.slug).exists():   # a restarted test worker seeds again: keep what is there
        return emit({'id': Hackathon.objects.get(slug=args.slug).pk, 'previous': None, 'existing': True})
    now = timezone.now()
    dates = _stage_dates(args.stage)
    base = dict(
        theme='t', description='d', status='LIVE', min_team_size=2, max_team_size=3, features={'ideas': True, 'team_finder': True, 'check_in': True},
        payment_stage='REGISTRATION' if args.fee else 'NONE', idea_fee_amount=args.fee, max_teams=args.max_teams or None,
        max_participants=args.max_participants or None, idea_review_required=True,
    )
    previous = None
    if args.previous:
        shift = timedelta(days=365)
        previous = Hackathon.objects.create(slug=f'{args.slug}-prev', title=f'{args.title} (last year)', **{**base, **{k: (v - shift if v else v) for k, v in dates.items()}})
        window = (previous.registration_closes_at - previous.registration_opens_at).days or 1
        _fill_teams(previous, args.previous, 'REGISTERED', previous.registration_opens_at, window, 'old')
    hack = Hackathon.objects.create(slug=args.slug, title=args.title, cloned_from=previous, **{**base, **dates})
    window = max(((hack.registration_closes_at or now) - hack.registration_opens_at).days, 1)
    span = min(window, max((now - hack.registration_opens_at).days, 1))
    _fill_teams(hack, args.teams, 'REGISTERED', hack.registration_opens_at, span, 'reg')
    _fill_teams(hack, args.forming, 'FORMING', now - timedelta(days=1), 1, 'form', members=1)
    if args.statements:
        from apps.hackathons.models import ProblemStatement
        domains = ['HealthTech', 'AgriTech', 'EdTech']
        for number in range(args.statements):
            ProblemStatement.objects.create(
                hackathon=hack, code=f'PS-{number + 1:02d}', title=f'Statement {number + 1}', domain=domains[number % len(domains)],
                max_teams=1 if number == 0 else None, order=number,
            )
        # Statement 1 is full: its one team picked it. Statement 2 has a team; the rest nobody has picked.
        picked = list(hack.teams.filter(status='REGISTERED').order_by('id')[:2])
        for team, code in zip(picked, ['PS-01', 'PS-02']):
            team.problem_statement = ProblemStatement.objects.get(hackathon=hack, code=code)
            team.save(update_fields=['problem_statement'])
    emit({'id': hack.pk, 'previous': previous.slug if previous else None})


def set_stage(args):
    from apps.hackathons.models import Hackathon
    Hackathon.objects.filter(slug=args.slug).update(**_stage_dates(args.stage))
    emit({'ok': True})


def add_payment(args):
    """Teams with a fee payment in the given state, submitted `--hours` ago."""
    from apps.hackathons.models import Hackathon, PaymentStatus, Team, TeamMember, TeamPayment
    hack = Hackathon.objects.get(slug=args.slug)
    team_status = {'PENDING': 'PAYMENT_PENDING', 'VERIFIED': 'REGISTERED', 'REJECTED': 'PAYMENT_REJECTED'}[args.status]
    if args.team_status:
        team_status = args.team_status
    for number in range(args.count):
        leader = _people(1, 'payer')[0]
        team = Team.objects.create(hackathon=hack, name=f'Payer {Team.objects.count()}', leader=leader, status=team_status)
        TeamMember.objects.create(team=team, hackathon=hack, user=leader, role='LEADER')
        txn = f'TX{Team.objects.count()}{number}'
        payment = TeamPayment.objects.create(
            hackathon=hack, team=team, team_name=team.name, leader_name=leader.first_name, leader_email=leader.email, amount=hack.idea_fee_amount,
            transaction_id=txn, transaction_key=txn.lower(), status=getattr(PaymentStatus, args.status),
        )
        TeamPayment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(hours=args.hours))
    emit({'made': args.count})


def add_ideas(args):
    """An idea in the given state for the first `--count` registered teams that have none."""
    from apps.hackathons.models import Hackathon, IdeaSubmission
    hack = Hackathon.objects.get(slug=args.slug)
    teams = list(hack.teams.filter(status='REGISTERED', idea__isnull=True).order_by('id')[:args.count])
    for team in teams:
        IdeaSubmission.objects.create(team=team, title=f'{team.name} idea', problem='p', solution='s', status=args.status, submitted_by=team.leader)
    emit({'made': len(teams)})


def add_withdrawal(args):
    from apps.hackathons.models import Hackathon, WithdrawalRequest
    team = Hackathon.objects.get(slug=args.slug).teams.filter(status='REGISTERED').order_by('id')[args.index]
    WithdrawalRequest.objects.get_or_create(team=team, status='PENDING', defaults=dict(requested_by=team.leader, reason='Our laptop broke'))
    emit({'team': team.name})


def arrive(args):
    """Check the first `--count` people of registered teams in at the arrival session."""
    from apps.hackathons.models import CheckIn, Hackathon, TeamMember
    hack = Hackathon.objects.get(slug=args.slug)
    main = hack.main_check_in_session()
    members = list(TeamMember.objects.filter(hackathon=hack, team__status='REGISTERED').select_related('team').order_by('id')[:args.count])
    for member in members:
        CheckIn.objects.get_or_create(hackathon=hack, session=main, user=member.user, defaults=dict(team=member.team))
    emit({'arrived': len(members)})


def check_in_codes(args):
    """The QR codes of the registered teams (in name order): each team's code and each member's own code."""
    from apps.hackathons.checkin import make_team_token, make_token
    from apps.hackathons.models import Hackathon
    hack = Hackathon.objects.get(slug=args.slug)
    teams = []
    for team in hack.teams.filter(status='REGISTERED').order_by('name'):
        members = [{'email': m.user.email, 'token': make_token(hack, m.user)} for m in team.memberships.select_related('user').order_by('id')]
        teams.append({'name': team.name, 'token': make_team_token(hack, team), 'members': members})
    emit(teams)


def make_round_judging_hackathon(args):
    """A hackathon with round judging on, registered teams, two judges and one plain round (judging not yet switched on)."""
    from apps.hackathons.models import Hackathon, HackathonStaff, Round
    from apps.hackathons.tests.helpers import make_team
    now = timezone.now()
    hack = Hackathon.objects.create(
        slug=args.slug, title='Round Judging Fest', theme='t', description='d', status='LIVE', min_team_size=1, max_team_size=3,
        start_date=now + timedelta(days=3), end_date=now + timedelta(days=4), features={'round_judging': True, 'judging': True},
    )
    for number in range(args.teams):
        leader = User.objects.create_user(
            username=f'{args.slug}-lead{number}', email=f'{args.slug}-lead{number}@example.org', password='x', first_name=f'Lead{number}',
        )
        make_team(hack, leader, name=f'Team {chr(65 + number)}')
    judges = []
    for name in ('Asha Rao', 'Ben Roy'):
        first, last = name.split()
        user = User.objects.create_user(
            username=f'{args.slug}-{first.lower()}', email=f'{first.lower()}.{args.slug}@example.org', password='Live!Pass123', first_name=first, last_name=last,
        )
        user.email_verified_at = timezone.now()
        user.save(update_fields=['email_verified_at'])
        HackathonStaff.objects.create(hackathon=hack, user=user, role='JUDGE', permissions=['judge'])
        judges.append({'email': user.email, 'name': name})
    round_obj = Round.objects.create(hackathon=hack, order=1, name='Semi-final', kind='PROJECT_REVIEW')
    from apps.hackathons.services import RoundService
    RoundService.populate_entries(round_obj)
    emit({'round_id': round_obj.pk, 'judges': judges})


def score_round(args):
    """Have a judge score every team they were given in a round, at `--percent` of the maximum on every criterion."""
    from apps.hackathons.models import Round, RoundAssignment
    from apps.hackathons.round_judging import RoundJudgingService, criteria_of
    round_obj = Round.objects.get(hackathon__slug=args.slug, name=args.round)
    judge = User.objects.get(email__iexact=args.email)
    criteria = criteria_of(round_obj)
    done = 0
    rows = RoundAssignment.objects.filter(round=round_obj, judge=judge, recused=False).select_related('entry__team')
    if args.team:
        rows = rows.filter(entry__team__name=args.team)
    for assignment in rows:
        scores = {str(c.id): round(c.max_score * args.percent / 100, 2) for c in criteria}
        RoundJudgingService.submit_review(round_obj, assignment.entry_id, judge, scores, 'live test')
        done += 1
    emit({'scored': done})


def round_state(args):
    from apps.hackathons.models import Round
    round_obj = Round.objects.get(hackathon__slug=args.slug, name=args.round)
    emit({
        'mode': round_obj.evaluation_mode, 'status': round_obj.evaluation_status, 'panel': round_obj.panel.count(),
        'ranks': dict(round_obj.entries.values_list('team__name', 'final_rank')),
        'statuses': dict(round_obj.entries.values_list('team__name', 'status')),
        'published': round_obj.results_published,
    })


def start_round_judging(args):
    """Switch a round to panel judging with two criteria and both judges, give every team an idea and a project, and start it."""
    from apps.hackathons.models import IdeaSubmission, Round, Submission
    from apps.hackathons.round_judging import RoundJudgingService as J
    round_obj = Round.objects.get(hackathon__slug=args.slug, name=args.round)
    for entry in round_obj.entries.select_related('team'):
        IdeaSubmission.objects.get_or_create(team=entry.team, defaults=dict(
            title=f'Idea number {entry.id}', problem='Waste is not sorted.', solution='Sensors in every bin.', plan='Week one.', tech_stack=['IoT'],
        ))
        Submission.objects.get_or_create(team=entry.team, defaults=dict(
            project_title=f'Project number {entry.id}', tagline='Smarter bins', description='We built it.', repo_url='https://github.com/example/bins',
        ))
    judges = list(User.objects.filter(hackathon_staff_roles__hackathon=round_obj.hackathon, hackathon_staff_roles__role='JUDGE').order_by('id'))
    J.configure(round_obj, None, {
        'evaluation_mode': 'JUDGED', 'assignment_mode': args.mode, 'judges_per_team': args.per_team, 'min_reviews_per_team': 1, 'blind': bool(args.blind),
    })
    J.set_criteria(round_obj, None, [{'name': 'Idea', 'max_score': 10, 'weight': 3}, {'name': 'Demo', 'max_score': 10, 'weight': 1}])
    J.set_panel(round_obj, None, [j.id for j in judges])
    J.start(round_obj, None)
    emit({'judges': len(judges)})


def close_round(args):
    from apps.hackathons.models import Round
    from apps.hackathons.round_judging import RoundJudgingService as J
    round_obj = Round.objects.get(hackathon__slug=args.slug, name=args.round)
    J.close(round_obj, None, force=True, reason='live test')
    emit({'closed': True})


def round_assignments(args):
    """The teams (by round entry id and name) each judge was given, and which of them they stepped aside from."""
    from apps.hackathons.models import RoundAssignment
    out = {}
    for row in RoundAssignment.objects.filter(round__hackathon__slug=args.slug, round__name=args.round).select_related('entry__team', 'judge'):
        out.setdefault(row.judge.email, []).append({'entry_id': row.entry_id, 'team': row.entry.team.name, 'recused': row.recused})
    emit(out)


def age_judge_invite(args):
    """Pretend the invitation went out five minutes ago, so it can be sent again (there is a one minute wait)."""
    from apps.hackathons.models import JudgeInvite
    JudgeInvite.objects.filter(hackathon__slug=args.slug, email__iexact=args.email).update(last_sent_at=timezone.now() - timedelta(minutes=5))
    emit({'ok': True})


def expire_setup_link(args):
    """Make every unused set-password link of this person run out."""
    from apps.accounts.models import PasswordSetupToken
    n = PasswordSetupToken.objects.filter(user__email__iexact=args.email, is_used=False).update(expires_at=timezone.now() - timedelta(minutes=1))
    emit({'expired': n})


def set_round_deadline(args):
    """Move a round's scoring deadline `--hours` from now (negative = already passed)."""
    from apps.hackathons.models import Round
    Round.objects.filter(hackathon__slug=args.slug, name=args.round).update(scoring_deadline=timezone.now() + timedelta(hours=args.hours))
    emit({'ok': True})


def publish_round(args):
    from apps.hackathons.models import Round
    Round.objects.filter(hackathon__slug=args.slug, name=args.round).update(results_published=True)
    emit({'ok': True})


def staff_perms(args):
    """Give someone a hackathon staff role with exactly these permissions."""
    from apps.hackathons.models import Hackathon, HackathonStaff
    HackathonStaff.objects.update_or_create(
        hackathon=Hackathon.objects.get(slug=args.slug), user=User.objects.get(email__iexact=args.email), defaults={'role': 'VOLUNTEER', 'permissions': args.perms},
    )
    emit({'ok': True})


parser = argparse.ArgumentParser()
sub = parser.add_subparsers(dest='command', required=True)
p = sub.add_parser('create_user'); p.set_defaults(fn=create_user)
p.add_argument('email'); p.add_argument('--password', default='Live!Pass123'); p.add_argument('--first-name', default='Dee')
p.add_argument('--role', default='NON_AFFILIATE'); p.add_argument('--verified', action='store_true'); p.add_argument('--staff', action='store_true'); p.add_argument('--phone', default='')
p.add_argument('--last-name', default=''); p.add_argument('--complete', action='store_true'); p.add_argument('--club-id', default='')
p = sub.add_parser('set_deadline'); p.set_defaults(fn=set_deadline); p.add_argument('email'); p.add_argument('--days', type=float, required=True)
p = sub.add_parser('get_user'); p.set_defaults(fn=get_user); p.add_argument('email')
p = sub.add_parser('count_users'); p.set_defaults(fn=count_users); p.add_argument('email')
p = sub.add_parser('make_form'); p.set_defaults(fn=make_form); p.add_argument('slug')
p = sub.add_parser('count_responses'); p.set_defaults(fn=count_responses); p.add_argument('slug'); p.add_argument('email')
p = sub.add_parser('make_upload_form'); p.set_defaults(fn=make_upload_form); p.add_argument('slug')
p = sub.add_parser('uploads'); p.set_defaults(fn=uploads); p.add_argument('slug')
p = sub.add_parser('object_exists'); p.set_defaults(fn=object_exists); p.add_argument('key')
p = sub.add_parser('stale_drafts'); p.set_defaults(fn=stale_drafts); p.add_argument('slug'); p.add_argument('--count', type=int, default=3)
p = sub.add_parser('make_idea_hackathon'); p.set_defaults(fn=make_idea_hackathon); p.add_argument('slug'); p.add_argument('--leader', required=True); p.add_argument('--judge')
p = sub.add_parser('make_project_hackathon'); p.set_defaults(fn=make_project_hackathon); p.add_argument('slug'); p.add_argument('--leader', required=True); p.add_argument('--judge')
p = sub.add_parser('project_state'); p.set_defaults(fn=project_state); p.add_argument('slug')
p = sub.add_parser('idea_state'); p.set_defaults(fn=idea_state); p.add_argument('slug')
p = sub.add_parser('user_profile'); p.set_defaults(fn=user_profile); p.add_argument('email')
p = sub.add_parser('make_finder_hackathon'); p.set_defaults(fn=make_finder_hackathon); p.add_argument('slug'); p.add_argument('--leader', required=True); p.add_argument('--rounds', type=int, default=0)
p = sub.add_parser('make_listing_hackathon'); p.set_defaults(fn=make_listing_hackathon); p.add_argument('slug'); p.add_argument('--description', required=True); p.add_argument('--start-days', type=float, default=30)
p.add_argument('--title', default='Card Check'); p.add_argument('--theme', default='Futuristic'); p.add_argument('--prize', default='₹60,000')
p = sub.add_parser('team_state'); p.set_defaults(fn=team_state); p.add_argument('slug')
p = sub.add_parser('make_payment_hackathon'); p.set_defaults(fn=make_payment_hackathon); p.add_argument('slug')
p.add_argument('--title', default='Pay To Play'); p.add_argument('--stage', default='REGISTRATION'); p.add_argument('--fee', type=int, default=200)
p.add_argument('--max-teams', type=int, default=0); p.add_argument('--waitlist', action='store_true'); p.add_argument('--min-team-size', type=int, default=1)
p = sub.add_parser('fill_seats'); p.set_defaults(fn=fill_seats); p.add_argument('slug'); p.add_argument('--count', type=int, required=True)
p = sub.add_parser('payments_state'); p.set_defaults(fn=payments_state); p.add_argument('slug')
p = sub.add_parser('team_status'); p.set_defaults(fn=team_status); p.add_argument('slug'); p.add_argument('name')
p = sub.add_parser('notifications'); p.set_defaults(fn=notifications); p.add_argument('email')
p = sub.add_parser('age_payments'); p.set_defaults(fn=age_payments); p.add_argument('slug'); p.add_argument('--hours', type=float, required=True)
p = sub.add_parser('staff_user'); p.set_defaults(fn=staff_user); p.add_argument('slug'); p.add_argument('email')
p = sub.add_parser('set_verification'); p.set_defaults(fn=set_verification); p.add_argument('email'); p.add_argument('--state', required=True, choices=['verified', 'unverified', 'overdue', 'disputed'])
p = sub.add_parser('user_state'); p.set_defaults(fn=user_state); p.add_argument('email')
p = sub.add_parser('club_id_state'); p.set_defaults(fn=club_id_state); p.add_argument('club_id')
p = sub.add_parser('make_sheet'); p.set_defaults(fn=make_sheet); p.add_argument('path'); p.add_argument('--rows', required=True)
p = sub.add_parser('list_seeker'); p.set_defaults(fn=list_seeker); p.add_argument('slug'); p.add_argument('email'); p.add_argument('--days', type=float, default=0)
p.add_argument('--skills', default='React'); p.add_argument('--note', default='')
p = sub.add_parser('ask_to_join'); p.set_defaults(fn=ask_to_join); p.add_argument('slug'); p.add_argument('email'); p.add_argument('--hours', type=float, default=1); p.add_argument('--message', default='Please take me in')
p = sub.add_parser('finder_state'); p.set_defaults(fn=finder_state); p.add_argument('slug')
p = sub.add_parser('celebrations_of'); p.set_defaults(fn=celebrations_of); p.add_argument('email')
p = sub.add_parser('award_celebration'); p.set_defaults(fn=award_celebration); p.add_argument('email'); p.add_argument('kind'); p.add_argument('key')
p.add_argument('--link', default=''); p.add_argument('--context', nargs='*', default=[])
p = sub.add_parser('expire_celebrations'); p.set_defaults(fn=expire_celebrations); p.add_argument('email')
p = sub.add_parser('shortlist'); p.set_defaults(fn=shortlist); p.add_argument('slug'); p.add_argument('--team', nargs='*', default=[]); p.add_argument('--reject', nargs='*', default=[])
p = sub.add_parser('make_winner'); p.set_defaults(fn=make_winner); p.add_argument('slug'); p.add_argument('team'); p.add_argument('--title', default='Winner')
p = sub.add_parser('make_overview_hackathon'); p.set_defaults(fn=make_overview_hackathon); p.add_argument('slug'); p.add_argument('--title', default='Overview Fest')
p.add_argument('--stage', default='registration', choices=['registration', 'ideas', 'selection', 'event', 'results']); p.add_argument('--teams', type=int, default=0); p.add_argument('--forming', type=int, default=0)
p.add_argument('--fee', type=int, default=0); p.add_argument('--max-teams', type=int, default=0); p.add_argument('--max-participants', type=int, default=0); p.add_argument('--previous', type=int, default=0); p.add_argument('--statements', type=int, default=0)
p = sub.add_parser('set_stage'); p.set_defaults(fn=set_stage); p.add_argument('slug'); p.add_argument('--stage', required=True, choices=['registration', 'ideas', 'selection', 'event', 'results'])
p = sub.add_parser('add_payment'); p.set_defaults(fn=add_payment); p.add_argument('slug'); p.add_argument('--status', default='PENDING', choices=['PENDING', 'VERIFIED', 'REJECTED']); p.add_argument('--hours', type=float, default=1); p.add_argument('--count', type=int, default=1); p.add_argument('--team-status', default='')
p = sub.add_parser('add_ideas'); p.set_defaults(fn=add_ideas); p.add_argument('slug'); p.add_argument('--count', type=int, default=1); p.add_argument('--status', default='SUBMITTED')
p = sub.add_parser('add_withdrawal'); p.set_defaults(fn=add_withdrawal); p.add_argument('slug'); p.add_argument('--index', type=int, default=0)
p = sub.add_parser('arrive'); p.set_defaults(fn=arrive); p.add_argument('slug'); p.add_argument('--count', type=int, default=1)
p = sub.add_parser('check_in_codes'); p.set_defaults(fn=check_in_codes); p.add_argument('slug')
p = sub.add_parser('make_round_judging_hackathon'); p.set_defaults(fn=make_round_judging_hackathon); p.add_argument('slug'); p.add_argument('--teams', type=int, default=4)
p = sub.add_parser('score_round'); p.set_defaults(fn=score_round); p.add_argument('slug'); p.add_argument('round'); p.add_argument('email'); p.add_argument('--percent', type=float, default=80); p.add_argument('--team')
p = sub.add_parser('round_state'); p.set_defaults(fn=round_state); p.add_argument('slug'); p.add_argument('round')
p = sub.add_parser('start_round_judging'); p.set_defaults(fn=start_round_judging); p.add_argument('slug'); p.add_argument('round'); p.add_argument('--mode', default='BALANCED'); p.add_argument('--per-team', type=int, default=1, dest='per_team'); p.add_argument('--blind', action='store_true')
p = sub.add_parser('close_round'); p.set_defaults(fn=close_round); p.add_argument('slug'); p.add_argument('round')
p = sub.add_parser('round_assignments'); p.set_defaults(fn=round_assignments); p.add_argument('slug'); p.add_argument('round')
p = sub.add_parser('age_judge_invite'); p.set_defaults(fn=age_judge_invite); p.add_argument('slug'); p.add_argument('email')
p = sub.add_parser('expire_setup_link'); p.set_defaults(fn=expire_setup_link); p.add_argument('email')
p = sub.add_parser('set_round_deadline'); p.set_defaults(fn=set_round_deadline); p.add_argument('slug'); p.add_argument('round'); p.add_argument('--hours', type=float, required=True)
p = sub.add_parser('publish_round'); p.set_defaults(fn=publish_round); p.add_argument('slug'); p.add_argument('round')
p = sub.add_parser('staff_perms'); p.set_defaults(fn=staff_perms); p.add_argument('slug'); p.add_argument('email'); p.add_argument('--perms', nargs='+', required=True)
p = sub.add_parser('make_event'); p.set_defaults(fn=make_event); p.add_argument('slug'); p.add_argument('--title', required=True)
p.add_argument('--start-hours', type=float, required=True); p.add_argument('--duration-hours', type=float, default=2); p.add_argument('--capacity', type=int, default=100)
p.add_argument('--attendance', action='store_true'); p.add_argument('--released', action='store_true')
p.add_argument('--poster', default=''); p.add_argument('--status', default='LIVE', choices=['LIVE', 'CLOSED'])
p = sub.add_parser('register_event'); p.set_defaults(fn=register_event); p.add_argument('slug'); p.add_argument('email'); p.add_argument('--scanned', action='store_true'); p.add_argument('--days-ago', type=float, default=5)
p = sub.add_parser('event_state'); p.set_defaults(fn=event_state); p.add_argument('slug')
p = sub.add_parser('set_reminder_emails'); p.set_defaults(fn=set_reminder_emails); p.add_argument('email'); p.add_argument('enabled', choices=['on', 'off'])
p = sub.add_parser('make_team_hackathon'); p.set_defaults(fn=make_team_hackathon); p.add_argument('slug'); p.add_argument('email'); p.add_argument('--title', default='Withdraw Hack'); p.add_argument('--team', default='Alpha'); p.add_argument('--start-days', type=float, default=20)
p = sub.add_parser('make_step_details_hackathon'); p.set_defaults(fn=make_step_details_hackathon); p.add_argument('slug'); p.add_argument('leader'); p.add_argument('inside'); p.add_argument('outside')
p = sub.add_parser('add_step_payment'); p.set_defaults(fn=add_step_payment); p.add_argument('slug'); p.add_argument('--reference', default='UPI-LIVE-1')
p = sub.add_parser('step_details_state'); p.set_defaults(fn=step_details_state); p.add_argument('slug')
p = sub.add_parser('team_status_of');p.set_defaults(fn=team_status_of); p.add_argument('slug'); p.add_argument('team')
for name, fn in (('send_event_reminders', send_event_reminders), ('mailbox', mailbox), ('clear_mailbox', clear_mailbox), ('clear_cache', clear_cache), ('run_reminders', run_reminders)):
    sub.add_parser(name).set_defaults(fn=fn)

arguments = parser.parse_args()
arguments.fn(arguments)
