"""Billing models — payment records for each gateway."""
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models


class CFPaymentRecord(models.Model):
    """Cashfree payment record — tracks ₹ INR credit purchases."""

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE,
        related_name='cf_payments',
        help_text='User who made this payment.',
    )
    cf_order_id = models.CharField(
        max_length=200, unique=True,
        help_text='Cashfree order ID — idempotency key.',
    )
    credits_added = models.PositiveIntegerField(
        default=10,
        help_text='Number of invoice credits applied from this payment.',
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='When this payment was recorded.',
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Cashfree Transaction'
        verbose_name_plural = 'Cashfree Transactions'

    def __str__(self):
        return f'{self.user} — {self.cf_order_id} (+{self.credits_added})'


class LSPaymentRecord(models.Model):
    """LemonSqueezy payment record — tracks $ USD credit purchases."""

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE,
        related_name='ls_payments',
        help_text='User who made this payment.',
    )
    ls_order_id = models.CharField(
        max_length=100, unique=True,
        help_text='LemonSqueezy order ID — idempotency key.',
    )
    credits_added = models.PositiveIntegerField(
        default=10,
        help_text='Number of invoice credits applied from this payment.',
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='When this payment was recorded.',
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'LemonSqueezy Transaction'
        verbose_name_plural = 'LemonSqueezy Transactions'

    def __str__(self):
        return f'{self.user} — {self.ls_order_id} (+{self.credits_added})'


class CryptoPayment(models.Model):
    """NOWPayments crypto payment — tracks USDT/BTC/ETH credit purchases."""

    STATUS_CHOICES = [
        ('waiting', 'Waiting'),
        ('confirming', 'Confirming'),
        ('confirmed', 'Confirmed'),
        ('sending', 'Sending'),
        ('partially_paid', 'Partially Paid'),
        ('finished', 'Finished'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
        ('expired', 'Expired'),
    ]

    user = models.ForeignKey(
        get_user_model(), on_delete=models.CASCADE,
        related_name='crypto_payments',
        help_text='User who initiated this crypto payment.',
    )
    nowpayments_id = models.CharField(
        max_length=64, unique=True,
        help_text='NOWPayments invoice ID — idempotency key.',
    )
    pay_currency = models.CharField(
        max_length=30,
        help_text='Cryptocurrency used for payment, e.g. usdt, btc.',
    )
    pay_amount = models.DecimalField(
        max_digits=24, decimal_places=8,
        help_text='Amount in pay_currency the user must send.',
    )
    pay_address = models.CharField(
        max_length=200,
        help_text='Wallet address to send the payment to.',
    )
    price_usd = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('1.00'),
        help_text='Price in USD equivalent.',
    )
    credits_to_add = models.IntegerField(
        default=10,
        help_text='Credits to apply once payment is confirmed.',
    )
    status = models.CharField(
        max_length=30, choices=STATUS_CHOICES, default='waiting',
        help_text='Current payment status from NOWPayments.',
    )
    credits_applied = models.BooleanField(
        default=False,
        help_text='Whether credits have been added to the user balance.',
    )
    expires_at = models.DateTimeField(
        help_text='Payment expiry time (20 minutes from creation).',
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='When this payment was created.',
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Crypto Transaction'
        verbose_name_plural = 'Crypto Transactions'

    def __str__(self):
        return f'{self.user} — {self.pay_currency.upper()} ({self.status})'
