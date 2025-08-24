from djoser.serializers import UserCreateSerializer as BaseUserCreateSerializer, UserSerializer as BaseUserSerializer
from .models import Users

class UserCreateSerializer(BaseUserCreateSerializer):
    class Meta(BaseUserCreateSerializer.Meta):
        model = Users
        fields = ('id', 'email', 'username', 'password', 'first_name', 'last_name', 'tipos')

class UserSerializer(BaseUserSerializer):
    class Meta(BaseUserSerializer.Meta):
        model = Users
        fields = ('id', 'email', 'username', 'first_name', 'last_name', 'tipos')
