"""Public-facing marketing views and SEO routes."""
from django.conf import settings
from django.core.mail import send_mail
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods


def _seo_context():
    """Build SEO context dict from current settings (lazy, supports override_settings)."""
    site_url = getattr(settings, 'SITE_URL', '')
    return {
        'site_url': site_url,
        'site_name': getattr(settings, 'SITE_NAME', ''),
        'site_description': getattr(settings, 'SITE_DESCRIPTION', ''),
        'og_image': getattr(settings, 'OG_IMAGE_URL', f'{site_url}/static/og-image.png'),
        'support_email': getattr(settings, 'SUPPORT_EMAIL', 'support@involab.io'),
    }


def landing(request):
    """Show landing page to all visitors (authenticated users see nav to dashboard)."""
    return render(request, 'marketing/landing.html', {**_seo_context(), 'user': request.user})


def how_to(request):
    """Step-by-step guide for using the platform."""
    return render(request, 'marketing/how_to.html', {**_seo_context(), 'user': request.user})


def solutions(request):
    """Custom solutions page — tailored builds, private deployments, white-label."""
    return render(request, 'marketing/solutions.html', {**_seo_context(), 'user': request.user})


def docs(request):
    """Developer documentation — REST API reference."""
    return render(request, 'marketing/docs.html', {**_seo_context(), 'user': request.user})


def docs_mcp(request):
    """MCP server integration guide — standalone crawlable page."""
    return render(request, 'marketing/docs_mcp.html', {**_seo_context(), 'user': request.user})


def faq(request):
    """Frequently asked questions page."""
    return render(request, 'marketing/faq.html', {**_seo_context(), 'user': request.user})


def privacy(request):
    """Privacy policy page."""
    return render(request, 'marketing/privacy.html', _seo_context())


def security(request):
    """Security overview — controls in place, what's hosted where, disclosure contact."""
    return render(request, 'marketing/security.html', _seo_context())


def terms(request):
    """Terms of service page."""
    return render(request, 'marketing/terms.html', _seo_context())


@require_http_methods(['GET', 'POST'])
def contact(request):
    """Contact / support form — sends email to the support alias."""
    ctx = {**_seo_context(), 'user': request.user}

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        subject = request.POST.get('subject', '').strip()
        message = request.POST.get('message', '').strip()

        errors = {}
        if not name:
            errors['name'] = 'Your name is required.'
        if not email or '@' not in email:
            errors['email'] = 'A valid email address is required.'
        if not subject:
            errors['subject'] = 'Please enter a subject.'
        if not message:
            errors['message'] = 'Message cannot be empty.'

        if errors:
            return render(request, 'marketing/contact.html', {
                **ctx, 'errors': errors,
                'form': {'name': name, 'email': email, 'subject': subject, 'message': message},
            })

        support_email = getattr(settings, 'SUPPORT_EMAIL', 'support@involab.io')
        send_mail(
            subject=f'[Support] {subject}',
            message=f'From: {name} <{email}>\n\n{message}',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[support_email],
            fail_silently=False,
        )
        return render(request, 'marketing/contact.html', {**ctx, 'sent': True})

    return render(request, 'marketing/contact.html', ctx)


def ads_txt(request):
    """Ads.txt — authorises Google AdSense to serve ads on this domain."""
    publisher_id = getattr(settings, 'ADSENSE_PUBLISHER_ID', '')
    if not publisher_id:
        return HttpResponse(status=404)
    # ads.txt uses the bare pub-... form, not the ca-pub-... client id.
    pub_id = publisher_id.removeprefix('ca-')
    return HttpResponse(
        f"google.com, {pub_id}, DIRECT, f08c47fec0942fa0\n",
        content_type='text/plain',
    )


def robots_txt(request):
    """Robots.txt — disallow private areas, point to sitemap."""
    site_url = getattr(settings, 'SITE_URL', '')
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin/\n"
        "Disallow: /user_admin/\n"
        "Disallow: /api/\n"
        "Disallow: /otp_login/\n"
        "Disallow: /media/\n"
        "Disallow: /health/\n"
        f"Sitemap: {site_url}/sitemap.xml\n"
    )
    return HttpResponse(content, content_type='text/plain')
