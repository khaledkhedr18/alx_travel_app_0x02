#Set Up Serializers:

#Create serializers in listings/serializers.py for Listing and Booking models.

from rest_framework import serializers
from django.conf import settings
import requests
from .models import  Listing, Booking, User, Payment
import uuid


class UserSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(max_length=255, required=False, read_only=True)
    last_name = serializers.CharField(max_length=255, required=False, read_only=True)
    phone_number = serializers.CharField(max_length=14, required=True)
    class Meta:
        model = User
        fields = ('id', 'username',
                  'email', 'first_name',
                  'phone_number', 'password',
                  'last_name'
                  )
        read_only_fields = ('id','password',
                            'phone_number', 'last_name',
                            'first_name',
                            )  # Prevent ID modification

class ListingSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    title = serializers.CharField(max_length=255, required=True)
    class Meta:
        model = Listing
        fields = '__all__'
        read_only_fields = ['id', 'created_at',
                            'updated_at','description',
                            'is_active', 'price',
                            'title','ceated_at',
                            'updated_at'
                            ]
        extra_kwargs = {
            'title': {'required': True, 'max_length': 255},
            'description': {'required': True},
            'price': {'required': True, 'max_digits': 10, 'decimal_places': 2},
            'is_active': {'default': True}
        }

class BookingSerializer(serializers.ModelSerializer):
        listings = ListingSerializer(many=True, read_only=True)
        user_id = serializers.PrimaryKeyRelatedField(
            read_only=True, source='user_id.username')
        start_date =serializers.DateField()
        end_date = serializers.DateField()
        total_price = serializers.DecimalField(
             max_digits=10,
             decimal_places=2,
             read_only=True
             )
        status = serializers.CharField(read_only=True)
        created_at = serializers.DateTimeField(read_only=True)
        updated_at = serializers.DateTimeField(read_only=True)
        property_id = serializers.PrimaryKeyRelatedField(
             many=True,
             read_only=True
             )


        def validate(self, data):
             '''
             Custom validation to ensure user is authenticated
             before creating a booking.
             '''
                # Check if the user is authenticated
             request = self.context.get('request')
             if not request.user.is_authenticated:
                 raise serializers.ValidationError("User must be authenticated to create a booking.")
             return data
        class Meta:
            model = Booking
            fields = '__all__'
            read_only_fields = ['booking_id', 'created_at',
                                'updated_at', 'status', 
                                'property_id', 'user_id',
                                'total_price','user_id',
                                'start_date','end_date',''
                                ]
            extra_kwargs = {
                'property_id': {'required': True},
                'user_id': {'required': True},
                'start_date': {'required': True},
                'end_date': {'required': True},
                'total_price': {
                     'required': True, 
                     'max_digits': 10,
                     'decimal_places': 2
                     },
                'status': {'default': 'Pending'}
            }



class PaymentSerializer(serializers.ModelSerializer):
    booking_id = serializers.PrimaryKeyRelatedField(read_only=True, source='booking.id')

    class Meta:
        model = Payment
        fields = (
            'id', 'booking_id', 'amount', 'payment_method',
            'transaction_id', 'ref_id', 'status', 'checkout_url',
            'created_at', 'updated_at'
        )
        read_only_fields = fields
        
class CreatePaymentSerializer(serializers.Serializer):
    booking_id = serializers.PrimaryKeyRelatedField(
        queryset=Booking.objects.all(),
        source='booking')
    amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2)
    payment_method = serializers.ChoiceField(
        choices=[('credit card', 'credit card'),
                 ('paypal', 'paypal'),
                 ('chapa', 'chapa')],
                 default='chapa')

    def validate_amount(self, value):
        """Ensure amount is positive."""
        if value <= 0:
            raise serializers.ValidationError("Amount must be a positive value.")
        return value

    def create(self, validated_data):
        """Create Payment object and interact with Chapa API."""
        booking = validated_data['booking']  # Access booking via validated_data
        amount = validated_data['amount']
        payment_method = validated_data['payment_method']

        # Prepare data for Chapa API
        chapa_data = {
            "amount": str(amount),  # Convert to string
            "currency": "USD",  # Or your desired currency
            "email": booking.user_id.email if booking.user_id else 'default@example.com',  # Safer email access
            "first_name": booking.user_id.first_name if booking.user_id else 'Guest', #Safer first name access
            "last_name": booking.user_id.last_name if booking.user_id else 'User', #Safer last name access
            "phone_number": booking.user_id.phone_number if booking.user_id else '0911111111', #safer phone number access
            "tx_ref": str(uuid.uuid4()),  # Unique transaction reference
            "callback_url": "https://webhook.site/077164d6-29cb-40df-ba29-8a00e59a7e60",  # Replace with your callback URL
            "return_url": "https://www.google.com/",  # Replace with your return URL
            "customization": {
                "title": "Payment for Booking",
                "description": f"Payment for booking ID: {booking.pk}"
            }
        }

        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",  # Replace with your actual secret key
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(settings.CHAPA_API_URL, headers=headers, json=chapa_data)
            response.raise_for_status()  # Raise HTTPError for bad responses (4xx or 5xx)
            chapa_response_data = response.json()

            if chapa_response_data.get('status') == 'success':
                transaction_id = chapa_response_data['data']['tx_ref'] or chapa_data['tx_ref']  # Or the correct field from Chapa
                checkout_url = chapa_response_data['data'].get('checkout_url')
                payment = Payment.objects.create(
                    booking=booking,  # Use the booking object directly
                    amount=amount,
                    payment_method=payment_method,
                    transaction_id=transaction_id,
                    checkout_url = checkout_url,
                    status='Pending'  # Initial status
                )
                return payment
            else:
                raise serializers.ValidationError(f"Chapa API Error: {chapa_response_data.get('message')}")

        except requests.exceptions.RequestException as e:
            raise serializers.ValidationError(f"Network error during Chapa API call: {str(e)}")
        except Exception as e:
            raise serializers.ValidationError(f"Unexpected error: {str(e)}")

    def update(self, instance, validated_data):
       raise NotImplementedError("Update is not supported for Payment.")
    class Meta:
        model = Payment
