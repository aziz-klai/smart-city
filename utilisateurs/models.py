from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UtilisateurManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Une adresse email est obligatoire.')
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        if extra_fields.get('is_staff') is not True or extra_fields.get('is_superuser') is not True:
            raise ValueError('Un superuser doit avoir is_staff et is_superuser à True.')
        return self.create_user(email, password, **extra_fields)


class Utilisateur(AbstractUser):
    """Modèle commun aux cinq apps de Smart City : email comme identifiant."""
    username = None
    nom = models.CharField(max_length=80)
    prenom = models.CharField(max_length=80)
    email = models.EmailField(unique=True)
    telephone = models.CharField(max_length=20, blank=True)
    date_naissance = models.DateField(null=True, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['nom', 'prenom']
    objects = UtilisateurManager()

    @property
    def statut(self):
        return 'actif' if self.is_active else 'inactif'

    def get_statut_display(self):
        return 'Actif' if self.is_active else 'Inactif'

    @property
    def age(self):
        if not self.date_naissance:
            return None
        today = timezone.localdate()
        birth = self.date_naissance
        return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))

    def __str__(self):
        return f'{self.prenom} {self.nom} ({self.email})'


class JournalConnexion(models.Model):
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='journaux_connexion',
    )
    date_heure = models.DateTimeField(default=timezone.now, db_index=True)
    succes = models.BooleanField()
    adresse_ip_pseudonymisee = models.CharField(max_length=64, blank=True)
    navigateur = models.CharField(max_length=40, blank=True)
    echecs_recents = models.PositiveSmallIntegerField(default=0)
    anomalie_detectee = models.BooleanField(default=False, db_index=True)
    score_anomalie = models.FloatField(null=True, blank=True)
    indices_anomalie = models.JSONField(default=list, blank=True)
    source_modele = models.CharField(max_length=12, blank=True)

    class Meta:
        ordering = ('-date_heure',)
        indexes = [
            models.Index(fields=('utilisateur', 'date_heure')),
            models.Index(fields=('succes', 'date_heure')),
        ]
        verbose_name = 'journal de connexion'
        verbose_name_plural = 'journaux de connexion'

    def __str__(self):
        resultat = 'réussie' if self.succes else 'échouée'
        return f'Connexion {resultat} · {self.date_heure:%d/%m/%Y %H:%M}'


class AlerteConnexion(models.Model):
    class Statut(models.TextChoices):
        A_TRAITER = 'a_traiter', 'À traiter'
        CONFIRMEE = 'confirmee', 'Anomalie confirmée'
        FAUSSE_ALERTE = 'fausse_alerte', 'Fausse alerte'
        TRAITEE = 'traitee', 'Traitée'

    class Risque(models.TextChoices):
        FAIBLE = 'faible', 'Faible'
        MODERE = 'modere', 'Modéré'
        ELEVE = 'eleve', 'Élevé'

    connexion = models.OneToOneField(
        JournalConnexion,
        on_delete=models.CASCADE,
        related_name='alerte',
    )
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='alertes_connexion',
    )
    creee_le = models.DateTimeField(default=timezone.now, db_index=True)
    niveau_risque = models.CharField(
        max_length=8,
        choices=Risque.choices,
        default=Risque.MODERE,
    )
    indices = models.JSONField(default=list)
    statut = models.CharField(
        max_length=16,
        choices=Statut.choices,
        default=Statut.A_TRAITER,
        db_index=True,
    )
    lue = models.BooleanField(default=False, db_index=True)
    traitee_le = models.DateTimeField(null=True, blank=True)
    traitee_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='alertes_traitees',
    )

    class Meta:
        ordering = ('-creee_le',)
        verbose_name = 'alerte de connexion'
        verbose_name_plural = 'alertes de connexion'

    def __str__(self):
        return f'Alerte {self.get_niveau_risque_display()} · {self.creee_le:%d/%m/%Y %H:%M}'


class Recuperation(models.Model):
    utilisateur = models.OneToOneField(Utilisateur, on_delete=models.CASCADE)
    session = models.CharField(max_length=64)
    empreinte = models.CharField(max_length=64)
    expiration = models.DateTimeField()
    essais = models.PositiveSmallIntegerField(default=0)
    autorisation = models.CharField(max_length=64, blank=True)


class DemandeOTP(models.Model):
    date = models.DateTimeField(db_index=True)
    ip = models.CharField(max_length=64, db_index=True)
    compte = models.CharField(max_length=64, db_index=True, blank=True)
