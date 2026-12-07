
from django.urls import path
from . import views
from . import payment_views


urlpatterns = [
    path('', views.home, name='home'),

    path(
        'hotel/<int:hotel_id>/',
        views.hotel_detail,
        name='hotel_detail'
    ),

    path(
        'register/',
        views.register,
        name='register'
    ),

    path(
        'login/',
        views.user_login,
        name='login'
    ),

    path(
        'logout/',
        views.user_logout,
        name='logout'
    ),

    path(
        'book/<int:room_id>/',
        views.create_booking,
        name='create_booking'
    ),

    path(
        'booking/success/<int:booking_id>/',
        views.booking_success,
        name='booking_success'
    ),

    path(
        'my-bookings/',
        views.booking_history,
        name='booking_history'
    ),

    path(
        'booking/cancel/<int:booking_id>/',
        views.cancel_booking,
        name='cancel_booking'
    ),

    path(
        'profile/',
        views.guest_profile,
        name='guest_profile'
    ),

    path(
        'payment/<int:booking_id>/',
        payment_views.initiate_payment,
        name='initiate_payment'
    ),

    path(
        'payment/verify/<int:booking_id>/',
        payment_views.verify_payment,
        name='verify_payment'
    ),
]
