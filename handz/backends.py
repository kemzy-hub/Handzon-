
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model

class EmailBackend(ModelBackend):
	"""
	Custom Authentication Backend to allow users to log in using their email and password.
	"""
	def authenticate(self, request, username=None, password=None, **kwargs):
		UserModel = get_user_model()
		if username is None:
			username = kwargs.get('email')
		try:
			user = UserModel.objects.get(email=username)
		except UserModel.DoesNotExist:
			return None
		if user.check_password(password) and self.user_can_authenticate(user):
			return user
		return None


