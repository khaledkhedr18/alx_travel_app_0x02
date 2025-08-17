from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework import viewsets, status
from rest_framework import viewsets
from rest_framework.response import Response
from django.conf import settings
from django.shortcuts import redirect

from .utils import verify_chapa_transaction
from .models import  Booking ,Listing, User, Payment
from .serializers import (BookingSerializer, ListingSerializer, 
                          UserSerializer, PaymentSerializer,
                          CreatePaymentSerializer)


class UserViewset(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = 'bookings'
    lookup_field = 'listings'

class BookingViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing user instances.
    """
    serializer_class = BookingSerializer
    queryset = Booking.objects.all()
    permission_classes = [IsAuthenticated]
    lookup_field = 'bookings'


class ListingViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing listing instances.
    """
    serializer_class = ListingSerializer
    queryset = Listing.objects.all()
    permission_classes = [IsAuthenticated]
    lookup_field = 'property'

    @action(detail=False, methods=['post'])
    def create_listing(self, request):
        """
        Create a new listing for the authenticated user.
        """
        serializer = self.serializer_class(data=request.data)
        if serializer.is_valid():
            serializer.save(user=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'])
    def retrieve_bookings(self, request, pk=None):
        """
        Retrieve all bookings for a specific listing.
        """
        listing = self.get_object()
        bookings = listing.bookings.all()
        serializer = BookingSerializer(bookings, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['put', 'patch'])
    def update_booking(self, request, pk=None):
        """
        Update a booking for a specific listing.
        """
        listing = self.get_object()
        booking = listing.bookings.filter(id=request.data['id']).first()
        if booking:
            serializer = BookingSerializer(booking, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        return Response({'error': 'Booking not found'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=['delete'])
    def delete_booking(self, request, pk=None):
        """
        Delete a booking for a specific listing.
        """
        listing = self.get_object()
        booking = listing.bookings.filter(id=request.data['id']).first()
        if booking:
            booking.delete()
            return Response({'message': 'Booking deleted'}, status=status.HTTP_204_NO_CONTENT)
        return Response({'error': 'Booking not found'}, status=status.HTTP_404_NOT_FOUND)


class PaymentViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]  # Optional: Require authentication
    queryset = Payment.objects.all()
    lookup_field = 'pk'

    def get_queryset(self):
        # Ensure users only see their own payments
        return Payment.objects.filter(booking__user=self.request.user)
    
    def get_serializer_class(self):
        if self.action == 'create':
            return CreatePaymentSerializer
        return PaymentSerializer

    def create(self, request):
        """
        Handles the creation of a payment (initiation).
        """
        serializer = PaymentSerializer(data=request.data)
        if serializer.is_valid(raise_exception=True): #use of raise_exception=True
            try:
                payment = serializer.create(serializer.validated_data)  # Use the create method from the serializer
                checkout_url = getattr(payment, 'checkout_url', None)
                data = {
                    'message': 'Payment initiated successfully.',
                    'payment_id': payment.pk,
                    'transaction_id': payment.transaction_id,
                }
                if checkout_url:
                    data['checkout_url'] = checkout_url
                return Response(data, status=status.HTTP_201_CREATED)
            except serializer.ValidationError as e:
                return Response(e.detail, status=status.HTTP_400_BAD_REQUEST)
            except Exception as e:
                return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
    @action(detail=False, methods=['get'], permission_classes=[AllowAny], url_path='callback')
    def chapa_callback(self, request):
        tx_ref = request.query_params.get("trx_ref")
        if not tx_ref:
            return Response({"detail": "Missing trx_ref"}, status=status.HTTP_400_BAD_REQUEST)

        resp = verify_chapa_transaction(tx_ref)
        if resp.get("status") != "success":
            return Response({"detail": "Verification failed.", **resp}, status=status.HTTP_400_BAD_REQUEST)

        data = resp.get("data", {})
        chapa_ref = data.get("tx_ref")
        try:
            payment = Payment.objects.get(transaction_id=chapa_ref)
            if payment.status == 'Pending':
                payment.ref_id = data.get("reference") or request.query_params.get("ref_id")
                payment.status = 'Completed'
                payment.save(update_fields=["status", "ref_id"])
        except Payment.DoesNotExist:
            return Response({"detail": "Payment not found."}, status=status.HTTP_404_NOT_FOUND)
        return redirect(settings.PAYMENT_SUCCESS_REDIRECT_URL)

    @action(detail=False, methods=['post'], url_path='verify')
    def verify(self, request):
        tx_ref = request.data.get("tx_ref")
        if not tx_ref:
            return Response({"detail": "tx_ref required"}, status=status.HTTP_400_BAD_REQUEST)

        resp = verify_chapa_transaction(tx_ref)
        status_val = resp.get("data", {}).get("status") or resp.get("status")
        payment = Payment.objects.filter(transaction_id=tx_ref).first()

        if not payment:
            return Response({"detail": "Payment not found."}, status=status.HTTP_404_NOT_FOUND)

        if status_val == "success" and payment.status != "Pending":
            payment.status = "Completed"
            payment.ref_id = resp["data"].get("reference", payment.ref_id)
            payment.save(update_fields=["status", "ref_id"])

        return Response({
            "tx_ref": tx_ref,
            "status": payment.status,
            "verified": status_val,
            **resp.get("data", {})
        })