
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import Hotel, Room, Guest, Booking


def home(request):
    hotels = Hotel.objects.filter(is_active=True)

    return render(request, 'bookings/home.html', {
        'hotels': hotels
    })


def hotel_detail(request, hotel_id):
    hotel = get_object_or_404(
        Hotel,
        id=hotel_id,
        is_active=True
    )

    rooms = Room.objects.filter(
        hotel=hotel,
        is_active=True
    )

    check_in = request.GET.get('check_in', '')
    check_out = request.GET.get('check_out', '')
    guests = request.GET.get('guests', '1')

    error = None
    searched = bool(check_in or check_out)

    start_date = None
    end_date = None
    guest_count = None

    try:
        guest_count = int(guests)

        if guest_count < 1:
            raise ValueError

    except (ValueError, TypeError):
        error = 'Enter a valid number of guests.'

    if not error:
        rooms = rooms.filter(capacity__gte=guest_count)

    if searched and not error:
        start_date = parse_date(check_in)
        end_date = parse_date(check_out)

        if not start_date or not end_date:
            error = 'Enter valid check-in and check-out dates.'

        elif start_date < timezone.localdate():
            error = 'Check-in cannot be in the past.'

        elif end_date <= start_date:
            error = 'Check-out must be after check-in.'

        if not error:
            booked_room_ids = Booking.objects.filter(
                check_in__lt=end_date,
                check_out__gt=start_date
            ).exclude(
                status='cancelled'
            ).values_list('room_id', flat=True)

            rooms = rooms.exclude(
                id__in=booked_room_ids
            )

    return render(request, 'bookings/hotel_detail.html', {
        'hotel': hotel,
        'rooms': rooms,
        'check_in': check_in,
        'check_out': check_out,
        'guests': guests,
        'error': error,
        'searched': searched,
        'today': timezone.localdate(),
    })


def register(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)

        if form.is_valid():
            user = form.save()

            Guest.objects.get_or_create(
                user=user,
                defaults={'phone_number': ''}
            )

            login(request, user)

            messages.success(
                request,
                'Account created successfully.'
            )

            return redirect('home')

    else:
        form = UserCreationForm()

    return render(request, 'registration/register.html', {
        'form': form
    })


def user_login(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        user = authenticate(
            request,
            username=request.POST.get('username'),
            password=request.POST.get('password')
        )

        if user is not None:
            login(request, user)
            return redirect('home')

        messages.error(
            request,
            'Invalid username or password.'
        )

    return render(request, 'registration/login.html')


def user_logout(request):
    if request.method == 'POST':
        logout(request)

    return redirect('home')


@login_required(login_url='login')
def create_booking(request, room_id):

    if request.method != 'POST':
        return redirect('home')

    check_in = parse_date(
        request.POST.get('check_in', '')
    )

    check_out = parse_date(
        request.POST.get('check_out', '')
    )

    try:
        guests = int(request.POST.get('guests', '1'))
    except (ValueError, TypeError):
        messages.error(request, 'Enter a valid guest count.')
        return redirect('home')

    if not check_in or not check_out:
        messages.error(
            request,
            'Select valid check-in and check-out dates.'
        )
        return redirect('home')

    if check_in < timezone.localdate():
        messages.error(
            request,
            'Check-in cannot be in the past.'
        )
        return redirect('home')

    if check_out <= check_in:
        messages.error(
            request,
            'Check-out must be after check-in.'
        )
        return redirect('home')

    if guests < 1:
        messages.error(
            request,
            'At least one guest is required.'
        )
        return redirect('home')

    try:
        with transaction.atomic():

            room = Room.objects.select_for_update().get(
                id=room_id,
                is_active=True,
                hotel__is_active=True
            )

            if guests > room.capacity:
                messages.error(
                    request,
                    'This room cannot accommodate that many guests.'
                )
                return redirect(
                    'hotel_detail',
                    hotel_id=room.hotel_id
                )

            overlapping_booking = Booking.objects.filter(
                room=room,
                check_in__lt=check_out,
                check_out__gt=check_in
            ).exclude(
                status='cancelled'
            ).exists()

            if overlapping_booking:
                messages.error(
                    request,
                    'This room is no longer available for those dates.'
                )
                return redirect(
                    'hotel_detail',
                    hotel_id=room.hotel_id
                )

            nights = (check_out - check_in).days

            total_amount = (
                room.price_per_night * Decimal(nights)
            )

            booking = Booking.objects.create(
                guest=request.user,
                room=room,
                check_in=check_in,
                check_out=check_out,
                number_of_guests=guests,
                total_amount=total_amount,
                status='pending'
            )

        return redirect(
            'booking_success',
            booking_id=booking.id
        )

    except Room.DoesNotExist:
        messages.error(
            request,
            'The selected room is unavailable.'
        )
        return redirect('home')


@login_required(login_url='login')
def booking_success(request, booking_id):

    booking = get_object_or_404(
        Booking.objects.select_related(
            'room',
            'room__hotel'
        ),
        id=booking_id,
        guest=request.user
    )

    return render(request, 'bookings/booking_success.html', {
        'booking': booking
    })


@login_required(login_url='login')
def booking_history(request):

    bookings = Booking.objects.filter(
        guest=request.user
    ).select_related(
        'room',
        'room__hotel'
    ).order_by('-created_at')

    return render(request, 'bookings/booking_history.html', {
        'bookings': bookings
    })


@login_required(login_url='login')
def cancel_booking(request, booking_id):

    if request.method != 'POST':
        return redirect('booking_history')

    with transaction.atomic():

        booking = get_object_or_404(
            Booking.objects.select_for_update(),
            id=booking_id,
            guest=request.user
        )

        if booking.status in ['pending', 'confirmed']:

            booking.status = 'cancelled'

            booking.save(update_fields=['status'])

            messages.success(
                request,
                'Your booking has been cancelled.'
            )

        else:
            messages.error(
                request,
                'This booking cannot be cancelled in its current status.'
            )

    return redirect('booking_history')


@login_required(login_url='login')
def guest_profile(request):

    profile, created = Guest.objects.get_or_create(
        user=request.user,
        defaults={'phone_number': ''}
    )

    if request.method == 'POST':

        phone_number = request.POST.get(
            'phone_number', ''
        ).strip()

        address = request.POST.get(
            'address', ''
        ).strip()

        date_of_birth = parse_date(
            request.POST.get('date_of_birth', '')
        )

        if not phone_number:
            messages.error(
                request,
                'Phone number is required.'
            )

        else:
            profile.phone_number = phone_number
            profile.address = address
            profile.date_of_birth = date_of_birth

            profile.save()

            messages.success(
                request,
                'Profile updated successfully.'
            )

            return redirect('guest_profile')

    return render(request, 'bookings/guest_profile.html', {
        'profile': profile
    })
