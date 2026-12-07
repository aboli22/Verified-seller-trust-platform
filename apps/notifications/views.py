from rest_framework.response import Response
from rest_framework.views import APIView

from .messages import render
from .models import Notification
from .services import mark_all_read, mark_read


class NotificationListView(APIView):
    def get(self, request):
        qs = Notification.objects.filter(user=request.user)
        if request.query_params.get("unread") == "1":
            qs = qs.filter(read_at__isnull=True)
        try:
            page = max(int(request.query_params.get("page", 1)), 1)
            size = min(max(int(request.query_params.get("page_size", 20)), 1), 100)
        except ValueError:
            page, size = 1, 20
        rows = qs.order_by("-id")[(page - 1) * size: page * size]
        return Response({"results": [{"id": n.id, "type": n.type, "message": render(n.type, n.params), "params": n.params,
                                      "created_at": n.created_at, "read_at": n.read_at} for n in rows]})


class UnreadCountView(APIView):
    def get(self, request):
        return Response({"unread": Notification.objects.filter(user=request.user, read_at__isnull=True).count()})


class MarkReadView(APIView):
    def post(self, request, notification_id):
        mark_read(request.user, notification_id)
        return Response(status=204)


class MarkAllReadView(APIView):
    def post(self, request):
        return Response({"updated": mark_all_read(request.user)})
