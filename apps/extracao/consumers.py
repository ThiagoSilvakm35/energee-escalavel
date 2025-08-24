from channels.generic.websocket import AsyncWebsocketConsumer
import json

class PDFProgressConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("pdf_progress", self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard("pdf_progress", self.channel_name)

    async def page_processed(self, event):
        uc = event['uc']
        page_number = event['page_number']
        total_pages = event['total_pages']
        status = event['status']
        await self.send(text_data=json.dumps({
            'page_number': page_number,
            'total_pages': total_pages,
            'status': status,
            'uc': uc
        }))