# ═════════════════════════════════════════════════════════════
#     MODEL DATA DAN LOGIKA BISNIS WEBSITE KeSanaSini (models.py)

#     ⤷ Mendefinisikan class yang merepresentasikan data utama website,
#       seperti User, Vehicle, Driver, Rental, RentalCancellation, Review, dan Notification.
#     ⤷ Mengatur struktur tabel database, atribut, serta relasi antar-model menggunakan SQLAlchemy ORM.
#     ⤷ Menyediakan method dan property untuk mengelola data serta menjalankan logika bisnis,
#       seperti perhitungan biaya sewa, pengelolaan status pesanan, dan denda.
#     ⤷ Menerapkan konsep OOP, seperti enkapsulasi, pewarisan, polimorfisme, dan asosiasi antarobjek.
#     ⤷ Menjadi penghubung antara objek Python dan database,
#       sehingga routes.py dapat mengakses serta mengelola data tanpa harus menulis query database secara manual.
# ═════════════════════════════════════════════════════════════



# ═════════════════════════════════════════════════════════════
#   A.   |   IMPORT
# ═════════════════════════════════════════════════════════════
# ↓ Mengimpor objek database SQLAlchemy dari app.
from app import db
from sqlalchemy.orm import synonym

# Catatan enkapsulasi: kolom dipetakan ke penyimpanan internal; getter/setter dan
# synonym mempertahankan API publik agar query SQLAlchemy dan route lama tetap kompatibel.
# Penyimpanan protected dipakai untuk data bersama pada pewarisan/akses antarmodel.
# ABC dan abstractmethod digunakan untuk mendefinisikan kontrak abstrak secara eksplisit.
from abc import ABC, abstractmethod
# ↓ Mengimpor fungsi untuk mengenkripsi password menjadi hash dan memeriksa password dengan hash yang tersimpan.
from werkzeug.security import generate_password_hash, check_password_hash
# ↓ Mengimpor datetime untuk mengelola tanggal dan waktu, serta timedelta untuk menghitung selisih atau durasi waktu.
from datetime import datetime, timedelta
# ↓ Mengimpor fungsi matematika, misalnya pembulatan ke atas menggunakan math.ceil().
import math
# ↓ Logging bawaan Python, dipakai untuk mencatat data rusak yang ditemukan saat membaca.
import logging
_log = logging.getLogger(__name__)
# ↓ Alat GENERICS: TypeVar (variabel tipe) dan Generic (induk kelas generik),
#   Callable untuk type hint fungsi/lambda yang dikirim sebagai argumen. Lihat bagian O.
from typing import Any, Callable, Generic, Iterator, TypeVar



# ═════════════════════════════════════════════════════════════
#   A2.  |   EXCEPTION KHUSUS APLIKASI
# ═════════════════════════════════════════════════════════════
# Hierarki exception diletakkan di models.py karena model adalah penjaga aturan bisnis:
# aturan yang dilanggar harus ditolak di tempat data dibuat/diubah (setter dan method
# perilaku), bukan hanya di route. routes.py cukup mengimpor kelas-kelas ini dan
# menangkap AppError di satu handler terpusat.
#
# Prinsip:
#   1. Kode yang MENDETEKSI pelanggaran aturan hanya melakukan `raise`.
#   2. Kode yang BISA berbuat sesuatu (rollback, tampilkan pesan) baru melakukan `except`.
#   3. Jalur BACA (property yang dipakai di template/setiap request) tetap toleran
#      terhadap data lama yang rusak, tetapi mencatat peringatan ke log, tidak diam-diam.
#
# Hierarki:
#   AppError
#   ├─ InputValidationError (422)  : InvalidRatingError, InvalidDateRangeError, InvalidTimeError,
#   │                                InvalidAccessoryError, InvalidInsuranceError
#   ├─ EntityNotFoundError (404)
#   ├─ BusinessRuleError (409)     : InvalidStatusTransitionError, CancellationNotAllowedError,
#   │                                RefundNotEligibleError, ReviewNotAllowedError,
#   │                                DriverUnavailableError, VehicleUnavailableError
#   ├─ DataConflictError (409)     : data bentrok saat disimpan (unique/foreign key)
#   ├─ DatabaseOperationError (500): kegagalan database lain
#   └─ FileStorageError (500)      : gagal menulis/menyalin berkas dokumen
class AppError(Exception):
    """Induk semua error aplikasi. Handler di routes.py cukup mengenali kelas ini."""
    code = 'APP_ERROR'
    http_status = 500
    default_message = 'Terjadi kesalahan pada sistem. Silakan coba lagi.'

    def __init__(self, message=None, *, redirect_to=None, details=None):
        self.message = message or self.default_message
        # Halaman tujuan setelah pesan error ditampilkan (opsional, diisi oleh route).
        self.redirect_to = redirect_to
        # Data tambahan untuk log/JSON, tidak ditampilkan di flash.
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self):
        return {'error': {'code': self.code, 'message': self.message,
                          'details': self.details}}


# ---- Input dari pengguna tidak valid ----
class InputValidationError(AppError):
    code = 'VALIDATION_ERROR'
    http_status = 422
    default_message = 'Data yang dimasukkan tidak valid.'

class InvalidRatingError(InputValidationError):
    code = 'INVALID_RATING'

class InvalidDateRangeError(InputValidationError):
    code = 'INVALID_DATE_RANGE'

class InvalidTimeError(InputValidationError):
    code = 'INVALID_TIME'

class InvalidAccessoryError(InputValidationError):
    code = 'INVALID_ACCESSORY'

class InvalidInsuranceError(InputValidationError):
    code = 'INVALID_INSURANCE'


# ---- Data tidak ditemukan ----
class EntityNotFoundError(AppError):
    code = 'NOT_FOUND'
    http_status = 404
    default_message = 'Data yang dicari tidak ditemukan.'


# ---- Aturan bisnis dilanggar (input benar, tetapi kondisi tidak mengizinkan) ----
class BusinessRuleError(AppError):
    code = 'BUSINESS_RULE'
    http_status = 409
    default_message = 'Aksi ini tidak diizinkan pada kondisi saat ini.'

class InvalidStatusTransitionError(BusinessRuleError):
    code = 'INVALID_TRANSITION'

class CancellationNotAllowedError(BusinessRuleError):
    code = 'CANCEL_NOT_ALLOWED'

class RefundNotEligibleError(BusinessRuleError):
    code = 'REFUND_NOT_ELIGIBLE'

class ReviewNotAllowedError(BusinessRuleError):
    code = 'REVIEW_NOT_ALLOWED'

class DriverUnavailableError(BusinessRuleError):
    code = 'DRIVER_UNAVAILABLE'

class VehicleUnavailableError(BusinessRuleError):
    code = 'VEHICLE_UNAVAILABLE'


# ---- Masalah data, database, dan berkas ----
class DataConflictError(AppError):
    code = 'DATA_CONFLICT'
    http_status = 409
    default_message = ('Data bentrok dengan data lain yang baru saja disimpan. '
                       'Silakan muat ulang halaman lalu coba lagi.')

class DatabaseOperationError(AppError):
    code = 'DATABASE_ERROR'
    http_status = 500
    default_message = 'Data gagal disimpan. Silakan coba lagi.'

class FileStorageError(AppError):
    code = 'FILE_STORAGE_ERROR'
    http_status = 500
    default_message = 'Berkas gagal disimpan. Silakan coba lagi.'


# ---- Fungsi validasi kecil yang dipakai berulang oleh setter di bawah ----
# Memastikan jam berformat HH:MM (contoh 09:30). Raise InvalidTimeError jika tidak.
def _cek_jam(nilai, label):
    try:
        datetime.strptime(nilai, '%H:%M')
    except (ValueError, TypeError) as e:
        raise InvalidTimeError(
            f'Format {label} harus HH:MM, contoh 10:00.',
            details={'value': nilai}
        ) from e
    return nilai


# Memastikan rating berupa bilangan bulat 1-5. boleh_kosong=True untuk rating sopir.
def _cek_rating(nilai, label, boleh_kosong=False):
    if nilai is None and boleh_kosong:
        return None
    # bool adalah turunan int di Python (True == 1), jadi ditolak secara eksplisit.
    if isinstance(nilai, bool) or not isinstance(nilai, int) or not 1 <= nilai <= 5:
        raise InvalidRatingError(f'{label} harus bilangan bulat 1 sampai 5.')
    return nilai



# ═════════════════════════════════════════════════════════════
#   B.   |   ABSTRAKSI PERHITUNGAN HARGA SEWA
# ═════════════════════════════════════════════════════════════


# Menentukan method yang harus dimiliki oleh class penghitung harga.
# [OOP - ABSTRAKSI]: class abstrak (ABC) dengan @abstractmethod yang mendefinisikan kontrak perhitungan harga.
# [SOLID - INTERFACE SEGREGATION PRINCIPLE]: kontrak hanya berisi SATU method (calculate_total) yang
# memang dibutuhkan semua penghitung harga, jadi tidak ada class yang dipaksa menulis method yang tidak dipakainya.
class AbstractRentalPricing(ABC):

    @abstractmethod
    def calculate_total(self, rental):
        # Setiap class turunannya harus menyediakan cara menghitung total.
        raise NotImplementedError


# Menghitung total biaya berdasarkan aturan harga yang digunakan website.
# [OOP - PEWARISAN & OVERRIDING]: mewarisi AbstractRentalPricing dan mengimplementasikan calculate_total().
# [SOLID - LISKOV SUBSTITUTION PRINCIPLE]: AbstractRentalPricing berjanji "calculate_total(rental)
# mengembalikan total biaya berupa angka". Class ini menepati janji itu (menjumlah biaya
# kendaraan, sopir, aksesori, dan asuransi) tanpa menambah syarat baru. Maka ia bisa
# menggantikan penghitung harga lain, misalnya ComponentRentalPricing, dan Rental.total_price 
class StandardRentalPricing(AbstractRentalPricing):

    def calculate_total(self, rental):
        # Total berasal dari biaya kendaraan, sopir, aksesori, dan asuransi.
        return (
            rental.vehicle_cost
            + rental.driver_cost
            + rental.accessories_cost
            + rental.insurance_cost
        )


# [OOP - INTERFACE]: kontrak satu komponen biaya (hanya satu method abstrak, tanpa logika).
# Prinsip SOLID: Interface Segregation (kontrak kecil) dan Open/Closed
# (biaya baru cukup dibuat sebagai class baru tanpa mengubah class lama).
# [SOLID - INTERFACE SEGREGATION PRINCIPLE]: kontrak hanya berisi SATU method (cost) yang memang
# dibutuhkan semua komponen biaya, jadi tidak ada class yang dipaksa menulis method yang tidak dipakainya.
# [SOLID - LISKOV SUBSTITUTION PRINCIPLE]: setiap komponen menepati janji CostComponent (mengembalikan nominal biaya berupa angka).
# [OOP - INTERFACE]: kontrak satu komponen biaya sewa.
# Interface hanya berisi method abstrak, tanpa logika. Setiap jenis biaya
# MENGHITUNG sendiri nominalnya, sehingga ComponentRentalPricing cukup
# memanggil cost() tanpa tahu cara menghitung tiap biaya (polimorfisme).
# SOLID: Open/Closed (biaya baru = class baru) dan Interface Segregation
# (kontrak hanya satu kemampuan).
class CostComponent(ABC):

    @abstractmethod
    def cost(self, rental):
        # Mengembalikan nominal biaya (int) untuk satu pesanan.
        raise NotImplementedError


# [OOP - IMPLEMENTASI INTERFACE + POLIMORFISME]: rumus tiap biaya dipindah ke
# sini, jadi tiap class mengimplementasi cost() dengan cara yang berbeda.
class VehicleCost(CostComponent):
    def cost(self, rental):
        # Harga kendaraan dikalikan lama penyewaan.
        if rental.vehicle is None:
            # Tanpa guard ini muncul AttributeError mentah, bahkan saat flush (lihat
            # TransactionTotalService) sehingga seluruh commit gagal tanpa penjelasan.
            raise EntityNotFoundError('Kendaraan pada pesanan ini tidak ditemukan.')
        return rental.duration_days * rental.vehicle.price_per_day


class DriverCost(CostComponent):
    def cost(self, rental):
        # Biaya sopir hanya dihitung jika pelanggan memilih sopir.
        return rental.duration_days * rental.DRIVER_FEE if rental.with_driver else 0


class AccessoriesCost(CostComponent):
    def cost(self, rental):
        # Menjumlahkan harga semua aksesori yang dipilih.
        return sum(rental.ACCESSORIES[k][1] for k in rental.accessory_keys)


class InsuranceCost(CostComponent):
    def cost(self, rental):
        # Menghitung biaya asuransi sesuai pilihan dan durasi sewa.
        kode = rental.insurance or 'dasar'
        if kode not in rental.INSURANCES:
            # Jalur baca tetap toleran (data lama), tetapi tidak lagi diam-diam.
            _log.warning('Asuransi tidak dikenal pada pesanan %s: %r (dihitung Rp0).',
                        rental.id, kode)
        price = rental.INSURANCES.get(kode, ('', 0))[1]
        return price * rental.duration_days


# Satu objek per jenis biaya, dipakai bersama oleh Rental dan penghitung total.
_VEHICLE_COST = VehicleCost()
_DRIVER_COST = DriverCost()
_ACCESSORIES_COST = AccessoriesCost()
_INSURANCE_COST = InsuranceCost()


# Menghitung total dari daftar komponen biaya yang diberikan.
# [SOLID - DEPENDENCY INVERSION]: bergantung pada CostComponent, bukan pada biaya konkret.
# Hasilnya sama persis dengan StandardRentalPricing.
# [SOLID - LISKOV SUBSTITUTION PRINCIPLE]: menepati janji AbstractRentalPricing (mengembalikan total
# biaya berupa angka). Dengan empat komponen yang didaftarkan di _RENTAL_PRICING, hasilnya
# sama persis dengan StandardRentalPricing, jadi keduanya bisa saling menggantikan dan
# Rental.total_price tidak terpengaruh.
# [SOLID - DEPENDENCY INVERSION]: bergantung pada interface CostComponent,
# bukan pada biaya konkret. Hasilnya sama dengan StandardRentalPricing.
class ComponentRentalPricing(AbstractRentalPricing):

    def __init__(self, components):
        self._components = list(components)

    def calculate_total(self, rental):
        return sum(c.cost(rental) for c in self._components)


# Objek ini digunakan oleh Rental untuk menghitung total biaya.
_RENTAL_PRICING = ComponentRentalPricing([
    _VEHICLE_COST,
    _DRIVER_COST,
    _ACCESSORIES_COST,
    _INSURANCE_COST,
])



# ═════════════════════════════════════════════════════════════════════════════
#   C.   |   USER MODEL (CLASS USER)
# ═════════════════════════════════════════════════════════════════════════════
# User mewarisi db.Model agar dapat dipetakan ke tabel database.
class User(db.Model):



    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT USER]
    # ═════════════════════════════════════════════════════════════════════════

    # Awalan kode akun jika tidak menggunakan jenis akun khusus.
    CODE_PREFIX = 'USR'

    # Membuat kode akun dari awalan dan ID pengguna.
    def get_code(self):
        return f"{self.CODE_PREFIX}-{self.id:04d}"


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA DIRI USER]
    # ──────────────────────────────────────────────────────────────────────────

    _id              = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self._id
    def set_id(self, value):
        self._id = value
    id = synonym("_id", descriptor=property(get_id, set_id))

    _name            = db.Column("name", db.String(100), nullable=False)
    # Getter dan setter untuk atribut name.
    def get_name(self):
        return self._name
    def set_name(self, value):
        self._name = value
    name = synonym("_name", descriptor=property(get_name, set_name))

    _birth_date      = db.Column("birth_date", db.Date, nullable=False)
    # Getter dan setter untuk atribut birth_date.
    def get_birth_date(self):
        return self._birth_date
    def set_birth_date(self, value):
        self._birth_date = value
    birth_date = synonym("_birth_date", descriptor=property(get_birth_date, set_birth_date))

    _gender          = db.Column("gender", db.String(20), nullable=False)
    # Getter dan setter untuk atribut gender.
    def get_gender(self):
        return self._gender
    def set_gender(self, value):
        self._gender = value
    gender = synonym("_gender", descriptor=property(get_gender, set_gender))

    _email           = db.Column("email", db.String(120), unique=True, nullable=False)
    # Getter dan setter untuk atribut email.
    def get_email(self):
        return self._email
    def set_email(self, value):
        self._email = value
    email = synonym("_email", descriptor=property(get_email, set_email))

    _phone           = db.Column("phone", db.String(20), nullable=False)
    # Getter dan setter untuk atribut phone.
    def get_phone(self):
        return self._phone
    def set_phone(self, value):
        self._phone = value
    phone = synonym("_phone", descriptor=property(get_phone, set_phone))

    _emergency_phone = db.Column("emergency_phone", db.String(20), nullable=False)
    # Getter dan setter untuk atribut emergency_phone.
    def get_emergency_phone(self):
        return self._emergency_phone
    def set_emergency_phone(self, value):
        self._emergency_phone = value
    emergency_phone = synonym("_emergency_phone", descriptor=property(get_emergency_phone, set_emergency_phone))

    __password_hash   = db.Column("password_hash", db.String(128), nullable=False)
    # Getter dan setter untuk atribut password_hash.
    def get_password_hash(self):
        return self.__password_hash
    def set_password_hash(self, value):
        self.__password_hash = value
    password_hash = synonym("_User__password_hash", descriptor=property(get_password_hash, set_password_hash))

    __ktp_file        = db.Column("ktp_file", db.String(255), nullable=True)
    # Getter dan setter untuk atribut ktp_file.
    def get_ktp_file(self):
        return self.__ktp_file
    def set_ktp_file(self, value):
        self.__ktp_file = value
    ktp_file = synonym("_User__ktp_file", descriptor=property(get_ktp_file, set_ktp_file))

    __sim_file        = db.Column("sim_file", db.String(255), nullable=True)
    # Getter dan setter untuk atribut sim_file.
    def get_sim_file(self):
        return self.__sim_file
    def set_sim_file(self, value):
        self.__sim_file = value
    sim_file = synonym("_User__sim_file", descriptor=property(get_sim_file, set_sim_file))


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA DIRI - Membedakan "ADMIN" & "USER" & "SUPERADMIN"]
    # ──────────────────────────────────────────────────────────────────────────

    __role            = db.Column("role", db.String(20), nullable=False, default='user')
    # Getter dan setter untuk atribut role.
    def get_role(self):
        return self.__role
    def set_role(self, value):
        self.__role = value
    role = synonym("_User__role", descriptor=property(get_role, set_role))


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA TAMBAHAN - Fitur kelola pelanggan dan admin]
    # ──────────────────────────────────────────────────────────────────────────

    _is_active       = db.Column("is_active", db.Boolean, nullable=False, default=True)
    # Getter dan setter untuk atribut is_active.
    def get_is_active(self):
        return self._is_active
    def set_is_active(self, value):
        self._is_active = value
    is_active = synonym("_is_active", descriptor=property(get_is_active, set_is_active))

    _profile_photo   = db.Column("profile_photo", db.String(255), nullable=True)
    # Getter dan setter untuk atribut profile_photo.
    def get_profile_photo(self):
        return self._profile_photo
    def set_profile_photo(self, value):
        self._profile_photo = value
    profile_photo = synonym("_profile_photo", descriptor=property(get_profile_photo, set_profile_photo))

    __ktp_number      = db.Column("ktp_number", db.String(20), nullable=True)
    # Getter dan setter untuk atribut ktp_number.
    def get_ktp_number(self):
        return self.__ktp_number
    def set_ktp_number(self, value):
        self.__ktp_number = value
    ktp_number = synonym("_User__ktp_number", descriptor=property(get_ktp_number, set_ktp_number))

    __sim_number      = db.Column("sim_number", db.String(20), nullable=True)
    # Getter dan setter untuk atribut sim_number.
    def get_sim_number(self):
        return self.__sim_number
    def set_sim_number(self, value):
        self.__sim_number = value
    sim_number = synonym("_User__sim_number", descriptor=property(get_sim_number, set_sim_number))

    # Total transaksi pelanggan (Rp) yang disimpan di database dan diperbarui otomatis
    # oleh listener Rental di bagian bawah file ini (real time).
    __total_transaction = db.Column("total_transaction", db.BigInteger, nullable=False, default=0)
    # Getter dan setter untuk atribut total_transaction.
    def get_total_transaction(self):
        return self.__total_transaction or 0
    def set_total_transaction(self, value):
        self.__total_transaction = int(value or 0)
    total_transaction = synonym("_User__total_transaction", descriptor=property(get_total_transaction, set_total_transaction))

    # SQLAlchemy menggunakan kolom role untuk menentukan jenis kelas objek User saat data dibaca dari database.
    __mapper_args__ = {'polymorphic_on': '_User__role'}         


    # ═════════════════════════════════════════════════════════════════════════
    #                           [METHOD USER]
    # ═════════════════════════════════════════════════════════════════════════

    # ENKAPSULASI:
    # Password diolah melalui method ini agar prosesnya terpusat.
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    # Memeriksa password yang dimasukkan dengan hash di database.
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)



# ═════════════════════════════════════════════════════════════════════════════
#   D.   |   KENDARAAN MODEL (CLASS VEHICLE)
# ═════════════════════════════════════════════════════════════════════════════

# Menyimpan data kendaraan yang tersedia untuk disewa.
class Vehicle(db.Model):



    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT VEHICLE]
    # ═════════════════════════════════════════════════════════════════════════
    

    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA VEHICLE]
    # ──────────────────────────────────────────────────────────────────────────

    __id              = db.Column("id", db.Integer, primary_key =True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_Vehicle__id", descriptor=property(get_id, set_id))

    __photo           = db.Column("photo", db.String(255), nullable=False)
    # Getter dan setter untuk atribut photo.
    def get_photo(self):
        return self.__photo
    def set_photo(self, value):
        self.__photo = value
    photo = synonym("_Vehicle__photo", descriptor=property(get_photo, set_photo))
    
    __brand           = db.Column("brand", db.String(50), nullable =False)
    # Getter dan setter untuk atribut brand.
    def get_brand(self):
        return self.__brand
    def set_brand(self, value):
        self.__brand = value
    brand = synonym("_Vehicle__brand", descriptor=property(get_brand, set_brand))
    
    __model           = db.Column("model", db.String(100), nullable=False)
    # Getter dan setter untuk atribut model.
    def get_model(self):
        return self.__model
    def set_model(self, value):
        self.__model = value
    model = synonym("_Vehicle__model", descriptor=property(get_model, set_model))
    
    __gallery         = db.Column("gallery", db.Text, nullable=True)  
    # Getter dan setter untuk atribut gallery.
    def get_gallery(self):
        return self.__gallery
    def set_gallery(self, value):
        self.__gallery = value
    gallery = synonym("_Vehicle__gallery", descriptor=property(get_gallery, set_gallery))
    
    __vehicle_number  = db.Column("vehicle_number", db.String(20), unique=True, nullable=False)
    # Getter dan setter untuk atribut vehicle_number.
    def get_vehicle_number(self):
        return self.__vehicle_number
    def set_vehicle_number(self, value):
        self.__vehicle_number = value
    vehicle_number = synonym("_Vehicle__vehicle_number", descriptor=property(get_vehicle_number, set_vehicle_number))
    
    __year            = db.Column("year", db.Integer, nullable=False)
    # Getter dan setter untuk atribut year.
    def get_year(self):
        return self.__year
    def set_year(self, value):
        self.__year = value
    year = synonym("_Vehicle__year", descriptor=property(get_year, set_year))
    
    __vehicle_type    = db.Column("vehicle_type", db.String(20), nullable=False)
    # Getter dan setter untuk atribut vehicle_type.
    def get_vehicle_type(self):
        return self.__vehicle_type
    def set_vehicle_type(self, value):
        self.__vehicle_type = value
    vehicle_type = synonym("_Vehicle__vehicle_type", descriptor=property(get_vehicle_type, set_vehicle_type))
    
    __seats           = db.Column("seats", db.Integer, nullable    =False)
    # Getter dan setter untuk atribut seats.
    def get_seats(self):
        return self.__seats
    def set_seats(self, value):
        self.__seats = value
    seats = synonym("_Vehicle__seats", descriptor=property(get_seats, set_seats))
    
    __luggage         = db.Column("luggage", db.Integer, nullable    =False, default     =0)
    # Getter dan setter untuk atribut luggage.
    def get_luggage(self):
        return self.__luggage
    def set_luggage(self, value):
        self.__luggage = value
    luggage = synonym("_Vehicle__luggage", descriptor=property(get_luggage, set_luggage))
    
    __price_per_day   = db.Column("price_per_day", db.Integer, nullable=False)
    # Getter dan setter untuk atribut price_per_day.
    def get_price_per_day(self):
        return self.__price_per_day
    def set_price_per_day(self, value):
        # Harga negatif akan merusak seluruh perhitungan total dan denda.
        try:
            angka = float(value)
        except (TypeError, ValueError) as e:
            raise InputValidationError('Harga sewa per hari harus berupa angka.') from e
        if angka < 0:
            raise InputValidationError('Harga sewa per hari tidak boleh negatif.')
        self.__price_per_day = value
    price_per_day = synonym("_Vehicle__price_per_day", descriptor=property(get_price_per_day, set_price_per_day))
    
    __rental_type     = db.Column("rental_type", db.String(30), nullable=False)
    # Getter dan setter untuk atribut rental_type.
    def get_rental_type(self):
        return self.__rental_type
    def set_rental_type(self, value):
        self.__rental_type = value
    rental_type = synonym("_Vehicle__rental_type", descriptor=property(get_rental_type, set_rental_type))
    
    
    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA TAMBAHAN - Fitur kelola kendaraan]
    # ──────────────────────────────────────────────────────────────────────────

    __color           = db.Column("color", db.String(30), nullable=True)
    # Getter dan setter untuk atribut color.
    def get_color(self):
        return self.__color
    def set_color(self, value):
        self.__color = value
    color = synonym("_Vehicle__color", descriptor=property(get_color, set_color))
    
    __chassis_number  = db.Column("chassis_number", db.String(50), unique=True, nullable=True)
    # Getter dan setter untuk atribut chassis_number.
    def get_chassis_number(self):
        return self.__chassis_number
    def set_chassis_number(self, value):
        self.__chassis_number = value
    chassis_number = synonym("_Vehicle__chassis_number", descriptor=property(get_chassis_number, set_chassis_number))
    
    __engine_number   = db.Column("engine_number", db.String(50), unique=True, nullable=True)
    # Getter dan setter untuk atribut engine_number.
    def get_engine_number(self):
        return self.__engine_number
    def set_engine_number(self, value):
        self.__engine_number = value
    engine_number = synonym("_Vehicle__engine_number", descriptor=property(get_engine_number, set_engine_number))
    
    __fuel            = db.Column("fuel", db.String(20), nullable=True, default='Bensin')
    # Getter dan setter untuk atribut fuel.
    def get_fuel(self):
        return self.__fuel
    def set_fuel(self, value):
        self.__fuel = value
    fuel = synonym("_Vehicle__fuel", descriptor=property(get_fuel, set_fuel))
    
    __transmission    = db.Column("transmission", db.String(20), nullable=True, default='Manual')
    # Getter dan setter untuk atribut transmission.
    def get_transmission(self):
        return self.__transmission
    def set_transmission(self, value):
        self.__transmission = value
    transmission = synonym("_Vehicle__transmission", descriptor=property(get_transmission, set_transmission))
    
    __engine_cc       = db.Column("engine_cc", db.Integer, nullable=True)
    # Getter dan setter untuk atribut engine_cc.
    def get_engine_cc(self):
        return self.__engine_cc
    def set_engine_cc(self, value):
        self.__engine_cc = value
    engine_cc = synonym("_Vehicle__engine_cc", descriptor=property(get_engine_cc, set_engine_cc))
    
    __facilities      = db.Column("facilities", db.Text, nullable=True)   
    # Getter dan setter untuk atribut facilities.
    def get_facilities(self):
        return self.__facilities
    def set_facilities(self, value):
        self.__facilities = value
    facilities = synonym("_Vehicle__facilities", descriptor=property(get_facilities, set_facilities))
    
    __notes           = db.Column("notes", db.Text, nullable=True)
    # Getter dan setter untuk atribut notes.
    def get_notes(self):
        return self.__notes
    def set_notes(self, value):
        self.__notes = value
    notes = synonym("_Vehicle__notes", descriptor=property(get_notes, set_notes))
    
    __is_active       = db.Column("is_active", db.Boolean, nullable=False, default=True)
    # Getter dan setter untuk atribut is_active.
    def get_is_active(self):
        return self.__is_active
    def set_is_active(self, value):
        self.__is_active = value
    is_active = synonym("_Vehicle__is_active", descriptor=property(get_is_active, set_is_active))
    
    # Koordinat kendaraan saat fitur tracking digunakan.
    _current_lat     = db.Column("current_lat", db.Float, nullable=True)
    # Getter dan setter untuk atribut current_lat.
    def get_current_lat(self):
        return self._current_lat
    def set_current_lat(self, value):
        self._current_lat = value
    current_lat = synonym("_current_lat", descriptor=property(get_current_lat, set_current_lat))
    
    _current_lng     = db.Column("current_lng", db.Float, nullable=True)
    # Getter dan setter untuk atribut current_lng.
    def get_current_lng(self):
        return self._current_lng
    def set_current_lng(self, value):
        self._current_lng = value
    current_lng = synonym("_current_lng", descriptor=property(get_current_lng, set_current_lng))



    # ═════════════════════════════════════════════════════════════════════════
    #                   [METHOD VEHICLE - INFORMASI KENDARAAN]
    # ═════════════════════════════════════════════════════════════════════════

    @property
    def full_name(self):
        # Menggabungkan merek dan model kendaraan.
        return f"{self.brand} {self.model}"

    # [KOLEKSI - LIST]: teks "AC, Audio, GPS" dipecah menjadi list lewat list comprehension.
    # List dipilih karena urutan fasilitas ingin tetap seperti yang ditulis admin.
    @property
    def facility_list(self):
        # Mengubah daftar fasilitas dari teks menjadi list.
        if not self.facilities:
            return []
        return [f.strip() for f in self.facilities.split(',')]

    @property
    def photo_list(self):
        # Menggabungkan foto utama dan foto tambahan.
        photos = [self.photo]
        if self.gallery:
            photos += [p.strip() for p in self.gallery.split(',')]
        return photos



    # ═════════════════════════════════════════════════════════════════════════
    #                   [METHOD VEHICLE - ULASAN DAN STATUS KENDARAAN]
    # ═════════════════════════════════════════════════════════════════════════

    @property
    def review_count(self):
        # Menghitung jumlah ulasan kendaraan.
        return len(self.reviews)

    @property
    def avg_rating(self):
        # Menghitung rata-rata nilai ulasan.
        if not self.reviews:
            return 0
        return round(sum(r.rating for r in self.reviews) / len(self.reviews), 1)

    def rating_count(self, star):
        # Menghitung jumlah ulasan dengan nilai tertentu.
        return sum(1 for r in self.reviews if r.rating == star)

    def rating_percent(self, star):
        # Menghitung persentase ulasan untuk nilai tertentu.
        if not self.reviews:
            return 0
        return round(self.rating_count(star) / len(self.reviews) * 100)

    # [KOLEKSI - URUTAN KHUSUS + LAMBDA]: aturan urut diberikan dari LUAR class lewat key=.
    # lambda r: r.created_at = "diberi ulasan r, ambil tanggalnya". reverse=True -> terbaru dulu,
    # lalu slicing [:2] mengambil dua teratas.
    @property
    def latest_reviews(self):
        # Mengambil dua ulasan terbaru.
        return sorted(self.reviews, key=lambda r: r.created_at, reverse=True)[:2]
    
    @property
    def current_status(self):
        # Memeriksa apakah kendaraan sedang digunakan untuk menyewa.
        active_rental = Rental.query.filter_by(
                        vehicle_id=self.id,
                        status=Rental.STATUS_BERJALAN
        ).first()
        if active_rental:
            return "Disewa"
        return "Tersedia"



# ═════════════════════════════════════════════════════════════════════════════
#   E.   |   SOPIL MODEL (CLASS DRIVER)
# ═════════════════════════════════════════════════════════════════════════════

# Menyimpan data sopir yang tersedia.
class Driver(db.Model):
    

    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT DRIVER]
    # ═════════════════════════════════════════════════════════════════════════


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA DRIVER]
    # ──────────────────────────────────────────────────────────────────────────

    __id              = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_Driver__id", descriptor=property(get_id, set_id))

    __name            = db.Column("name", db.String(100), nullable=False)
    # Getter dan setter untuk atribut name.
    def get_name(self):
        return self.__name
    def set_name(self, value):
        self.__name = value
    name = synonym("_Driver__name", descriptor=property(get_name, set_name))
    
    __phone           = db.Column("phone", db.String(20), nullable=False)
    # Getter dan setter untuk atribut phone.
    def get_phone(self):
        return self.__phone
    def set_phone(self, value):
        self.__phone = value
    phone = synonym("_Driver__phone", descriptor=property(get_phone, set_phone))
    
    __is_available    = db.Column("is_available", db.Boolean, nullable=False, default=True)
    # Getter dan setter untuk atribut is_available.
    def get_is_available(self):
        return self.__is_available
    def set_is_available(self, value):
        self.__is_available = value
    is_available = synonym("_Driver__is_available", descriptor=property(get_is_available, set_is_available))
    
    __photo           = db.Column("photo", db.String(255), nullable=True, default='default_driver.png')
    # Getter dan setter untuk atribut photo.
    def get_photo(self):
        return self.__photo
    def set_photo(self, value):
        self.__photo = value
    photo = synonym("_Driver__photo", descriptor=property(get_photo, set_photo))
    
    __created_at      = db.Column("created_at", db.DateTime, nullable=False, default=datetime.now)
    # Getter dan setter untuk atribut created_at.
    def get_created_at(self):
        return self.__created_at
    def set_created_at(self, value):
        self.__created_at = value
    created_at = synonym("_Driver__created_at", descriptor=property(get_created_at, set_created_at))


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA TAMBAHAN - Fitur kelola sopir]
    # ──────────────────────────────────────────────────────────────────────────

    __address         = db.Column("address", db.String(255), nullable=True)
    # Getter dan setter untuk atribut address.
    def get_address(self):
        return self.__address
    def set_address(self, value):
        self.__address = value
    address = synonym("_Driver__address", descriptor=property(get_address, set_address))

    __description     = db.Column("description", db.Text, nullable=True)
    # Getter dan setter untuk atribut description.
    def get_description(self):
        return self.__description
    def set_description(self, value):
        self.__description = value
    description = synonym("_Driver__description", descriptor=property(get_description, set_description))
    
    __sim_photo       = db.Column("sim_photo", db.String(255), nullable=True)
    # Getter dan setter untuk atribut sim_photo.
    def get_sim_photo(self):
        return self.__sim_photo
    def set_sim_photo(self, value):
        self.__sim_photo = value
    sim_photo = synonym("_Driver__sim_photo", descriptor=property(get_sim_photo, set_sim_photo))

    __ktp_photo       = db.Column("ktp_photo", db.String(255), nullable=True)
    # Getter dan setter untuk atribut ktp_photo.
    def get_ktp_photo(self):
        return self.__ktp_photo
    def set_ktp_photo(self, value):
        self.__ktp_photo = value
    ktp_photo = synonym("_Driver__ktp_photo", descriptor=property(get_ktp_photo, set_ktp_photo))

    # ═════════════════════════════════════════════════════════════════════════
    #                           [METHOD DRIVER]
    # ═════════════════════════════════════════════════════════════════════════

    @property
    def code(self):
        # Membuat kode sopir dari ID-nya.
        return f"SP{self.id:03d}"

# [OOP - ENKAPSULASI]: query penyewaan aktif dibungkus di dalam objek sopir.
    @property
    def current_rental(self):
        # Mengambil pesanan aktif terbaru yang menggunakan sopir ini.
        aktif = [
            Rental.STATUS_MENUNGGU_KONFIRMASI,
            Rental.STATUS_PENGAMBILAN,
            Rental.STATUS_DIPAKAI,
            Rental.STATUS_PENGEMBALIAN]
        return (Rental.query
                .filter(Rental.driver_id == self.id, Rental.status.in_(aktif))
                .order_by(Rental.start_date.desc())
                .first())

# [OOP - ABSTRAKSI]: menyembunyikan aturan penentuan status dari pemanggil.
    @property
    def status_label(self):
        # Menentukan status sopir berdasarkan pesanan aktifnya.
        r = self.current_rental
        if r is None:
            return 'Tersedia'
        if r.status == Rental.STATUS_MENUNGGU_KONFIRMASI:
            return 'Menunggu Konfirmasi'
        return 'Berjalan'

    @property
    def total_orders(self):
        # Menghitung pesanan yang tidak batal dalam setahun terakhir.
        batas = datetime.now() - timedelta(days=365)
        return (Rental.query
                .filter(Rental.driver_id == self.id,
                        Rental.status != Rental.STATUS_BATAL,
                        Rental.created_at >= batas)
                .count())

# [OOP - ENKAPSULASI]: agregasi rating dihitung di dalam class.
# [KOLEKSI - SET + TUPLE]: set comprehension membuang pasangan (user, kendaraan) yang kembar,
# sehingga pelanggan yang menyewa kendaraan sama berkali-kali tidak membuat ulasannya
# terhitung berulang. Isinya tuple karena isi set wajib hashable (list tidak bisa).
    @property
    def avg_rating(self):
        # Menghitung rata-rata ulasan dari kendaraan pada pesanan yang selesai.
        pasangan = {(r.user_id, r.vehicle_id) for r in self.rentals
                    if r.status == Rental.STATUS_SELESAI}
        nilai = [rv.rating for (u, v) in pasangan
                 for rv in Review.query.filter_by(user_id=u, vehicle_id=v)]
        return round(sum(nilai) / len(nilai), 2) if nilai else 0

# [OOP - ENKAPSULASI]: agregasi rating dihitung di dalam class.
    @property
    def rating_label(self):
        # Mengubah nilai rata-rata menjadi keterangan.
        n = self.avg_rating
        if n >= 4.5:
            return 'Sangat Baik'
        if n >= 3.5:
            return 'Baik'
        return 'Cukup' if n > 0 else 'Belum ada penilaian'



# ═════════════════════════════════════════════════════════════
#   F.   |   PESANAN MODEL (CLASS RENTAL)
# ═════════════════════════════════════════════════════════════

# Menyimpan pesanan sewa beserta biaya, status, dan denda.
class Rental(db.Model):
    


    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT RENTAL]
    # ═════════════════════════════════════════════════════════════════════════
    

    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [STATUS PESANAN]
    # ──────────────────────────────────────────────────────────────────────────

    STATUS_MENUNGGU_BAYAR       = 'Menunggu Pembayaran'
    STATUS_MENUNGGU_KONFIRMASI  = 'Menunggu Konfirmasi'
    STATUS_PENGAMBILAN          = 'Kendaraan Dalam Pengambilan'
    STATUS_DIPAKAI              = 'Kendaraan Sedang Dipakai'
    STATUS_PENGEMBALIAN         = 'Dalam Proses Pengembalian'
    STATUS_SELESAI              = 'Selesai'
    STATUS_BATAL                = 'Batal'

    # [KOLEKSI - LIST]: list dipilih karena URUTAN status penting (alur dari awal sampai selesai)
    # dan dipakai untuk pengecekan keanggotaan (value in ALL_STATUS).
    # Daftar status yang diperbolehkan dalam proses penyewaan.
    ALL_STATUS = [
        STATUS_MENUNGGU_BAYAR, STATUS_MENUNGGU_KONFIRMASI, 
        STATUS_PENGAMBILAN, STATUS_DIPAKAI, 
        STATUS_PENGEMBALIAN, STATUS_SELESAI, STATUS_BATAL
    ]

    # [KOLEKSI - DICT]: pasangan kunci -> nilai (status sekarang -> status berikutnya).
    # Status berikutnya langsung dicari lewat kunci, tanpa looping satu per satu.
    # Menentukan status berikutnya dalam alur penyewaan.
    ALUR_STATUS = {
        STATUS_MENUNGGU_KONFIRMASI: STATUS_PENGAMBILAN,
        STATUS_PENGAMBILAN: STATUS_DIPAKAI,
        STATUS_DIPAKAI: STATUS_PENGEMBALIAN,
        STATUS_PENGEMBALIAN: STATUS_SELESAI,
    }

    # Menentukan status yang bisa dibatalkan.
    STATUS_BISA_BATAL = [
        STATUS_MENUNGGU_BAYAR,
        STATUS_MENUNGGU_KONFIRMASI,
        STATUS_PENGAMBILAN,
    ]

    # Nama status lama tetap dipakai agar kode yang sudah ada tidak rusak.
    STATUS_MENUNGGU = STATUS_MENUNGGU_KONFIRMASI
    STATUS_BERJALAN = STATUS_DIPAKAI

    # Biaya sopir per hari.
    DRIVER_FEE = 150000

    # [KOLEKSI - DICT + TUPLE]: kunci = kode aksesori (unik, tidak boleh kembar),
    # nilai = tuple (nama, harga). Tuple dipakai karena pasangan nama-harga bersifat tetap.
    # Contoh: ACCESSORIES['kursi_bayi'][1] -> 15000 (langsung ketemu lewat kunci).
    # Nama dan harga aksesori.
    ACCESSORIES = {
        'kursi_bayi'    :  ('Kursi Bayi (Baby Car Seat)', 15000),
        'phone_holder'  :  ('Phone holder', 5000),
        'bantal'        :  ('Bantal', 5000),
        'selimut'       :  ('Selimut', 10000),
        'helm_tambahan' :  ('Helm tambahan', 10000),
        'jas_hujan'     :  ('Jas hujan', 5000),
        'box_belakang'  :  ('Box belakang', 15000),
    }

    # [KOLEKSI - DICT BERISI LIST]: satu kode aksesori bisa cocok untuk lebih dari satu jenis.
    # Menentukan jenis kendaraan yang bisa menggunakan setiap aksesori.
    ACCESSORY_TYPES = {
        'kursi_bayi'    :   ['mobil'],
        'phone_holder'  :   ['mobil', 'motor'],
        'bantal'        :   ['mobil'],
        'selimut'       :   ['mobil'],
        'helm_tambahan' :   ['motor'],
        'jas_hujan'     :   ['motor'],
        'box_belakang'  :   ['motor'],
    }

    # Pilihan asuransi beserta biayanya.
    INSURANCES = {                          
        'dasar'     :   ('Dasar', 0),
        'lengkap'   :   ('Lengkap', 50000),
    }


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA PESANAN]
    # ──────────────────────────────────────────────────────────────────────────

    __id                  = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_Rental__id", descriptor=property(get_id, set_id))
    
    __booking_code        = db.Column("booking_code", db.String(20), unique=True, nullable=False)
    # Getter dan setter untuk atribut booking_code.
    def get_booking_code(self):
        return self.__booking_code
    def set_booking_code(self, value):
        self.__booking_code = value
    booking_code = synonym("_Rental__booking_code", descriptor=property(get_booking_code, set_booking_code))

    __user_id             = db.Column("user_id", db.Integer, db.ForeignKey('user.id'), nullable=False)
    # Getter dan setter untuk atribut user_id.
    def get_user_id(self):
        return self.__user_id
    def set_user_id(self, value):
        self.__user_id = value
    user_id = synonym("_Rental__user_id", descriptor=property(get_user_id, set_user_id))
    
    __vehicle_id          = db.Column("vehicle_id", db.Integer, db.ForeignKey('vehicle.id'), nullable=False)
    # Getter dan setter untuk atribut vehicle_id.
    def get_vehicle_id(self):
        return self.__vehicle_id
    def set_vehicle_id(self, value):
        self.__vehicle_id = value
    vehicle_id = synonym("_Rental__vehicle_id", descriptor=property(get_vehicle_id, set_vehicle_id))
    
    __driver_id           = db.Column("driver_id", db.Integer, db.ForeignKey('driver.id'), nullable=True) # Tambahan Relasi Sopir
    # Getter dan setter untuk atribut driver_id.
    def get_driver_id(self):
        return self.__driver_id
    def set_driver_id(self, value):
        self.__driver_id = value
    driver_id = synonym("_Rental__driver_id", descriptor=property(get_driver_id, set_driver_id))

    __start_date          = db.Column("start_date", db.Date, nullable=False)
    # Getter dan setter untuk atribut start_date.
    def get_start_date(self):
        return self.__start_date
    def set_start_date(self, value):
        self.__start_date = value
    start_date = synonym("_Rental__start_date", descriptor=property(get_start_date, set_start_date))
    
    __end_date            = db.Column("end_date", db.Date, nullable=False)
    # Getter dan setter untuk atribut end_date.
    def get_end_date(self):
        return self.__end_date
    def set_end_date(self, value):
        self.__end_date = value
    end_date = synonym("_Rental__end_date", descriptor=property(get_end_date, set_end_date))


    # Tanggal dan jam disimpan terpisah.

    __pickup_time         = db.Column("pickup_time", db.String(5), nullable=False, default='10:00')
    # Getter dan setter untuk atribut pickup_time.
    def get_pickup_time(self):
        return self.__pickup_time
    def set_pickup_time(self, value):
        # Format jam divalidasi di sini agar jam rusak tidak pernah masuk database.
        self.__pickup_time = _cek_jam(value, 'jam pengambilan')
    pickup_time = synonym("_Rental__pickup_time", descriptor=property(get_pickup_time, set_pickup_time))
    
    __return_time         = db.Column("return_time", db.String(5), nullable=False, default='10:00')
    # Getter dan setter untuk atribut return_time.
    def get_return_time(self):
        return self.__return_time
    def set_return_time(self, value):
        self.__return_time = _cek_jam(value, 'jam pengembalian')
    return_time = synonym("_Rental__return_time", descriptor=property(get_return_time, set_return_time))

    
    __status              = db.Column("status", db.String(50), nullable=False, default=STATUS_MENUNGGU_BAYAR)
    # Getter dan setter untuk atribut status.
    def get_status(self):
        return self.__status
    def set_status(self, value):
        # Status di luar daftar resmi ditolak, termasuk jika diisi langsung tanpa change_status().
        if value not in self.ALL_STATUS:
            raise InvalidStatusTransitionError(
                f'Status "{value}" tidak dikenal.',
                details={'allowed': self.ALL_STATUS}
            )
        self.__status = value
    status = synonym("_Rental__status", descriptor=property(get_status, set_status))
    
    __created_at          = db.Column("created_at", db.DateTime, nullable=False, default=datetime.now)
    # Getter dan setter untuk atribut created_at.
    def get_created_at(self):
        return self.__created_at
    def set_created_at(self, value):
        self.__created_at = value
    created_at = synonym("_Rental__created_at", descriptor=property(get_created_at, set_created_at))


    # Informasi pembayaran dan pembatalan.


# [OOP - ENKAPSULASI]: data pembayaran bersifat dan hanya diakses lewat getter/setter.
    __payment_method      = db.Column("payment_method", db.String(50), nullable=True)
    # Getter dan setter untuk atribut payment_method.
    def get_payment_method(self):
        return self.__payment_method
    def set_payment_method(self, value):
        self.__payment_method = value
    payment_method = synonym("_Rental__payment_method", descriptor=property(get_payment_method, set_payment_method))

# [OOP - ENKAPSULASI]: data pembayaran bersifat dan hanya diakses lewat getter/setter.
    __payment_status      = db.Column("payment_status", db.String(20), nullable=False, default='Belum Lunas') # 'Lunas' / 'Belum Lunas'
    # Getter dan setter untuk atribut payment_status.
    def get_payment_status(self):
        return self.__payment_status
    def set_payment_status(self, value):
        # Hanya tiga nilai yang dipakai aplikasi; nilai lain pasti salah ketik.
        if value not in ('Lunas', 'Belum Lunas', 'Menunggu Konfirmasi'):
            raise InputValidationError(f'Status pembayaran "{value}" tidak dikenal.')
        self.__payment_status = value
    payment_status = synonym("_Rental__payment_status", descriptor=property(get_payment_status, set_payment_status))
    
    __cancellation_reason = db.Column("cancellation_reason", db.String(500), nullable=True)
    # Getter dan setter untuk atribut cancellation_reason.
    def get_cancellation_reason(self):
        return self.__cancellation_reason
    def set_cancellation_reason(self, value):
        # Kolom hanya menampung 500 karakter; None berarti alasan dihapus.
        if value is not None and len(str(value)) > 500:
            raise InputValidationError('Alasan pembatalan maksimal 500 karakter.')
        self.__cancellation_reason = value
    cancellation_reason = synonym("_Rental__cancellation_reason", descriptor=property(get_cancellation_reason, set_cancellation_reason))

    
    # Pilihan layanan tambahan saat menyewa.

    __with_driver         = db.Column("with_driver", db.Boolean, nullable=False, default=False)
    # Getter dan setter untuk atribut with_driver.
    def get_with_driver(self):
        return self.__with_driver
    def set_with_driver(self, value):
        self.__with_driver = value
    with_driver = synonym("_Rental__with_driver", descriptor=property(get_with_driver, set_with_driver))
    
    __accessories         = db.Column("accessories", db.String(200), nullable=True, default='')  
    # Getter dan setter untuk atribut accessories.
    def get_accessories(self):
        return self.__accessories
    def set_accessories(self, value):
        # Setiap kode aksesori harus dikenal. Sebelumnya kode asing dibuang diam-diam
        # oleh accessory_keys sehingga pelanggan mengira aksesori terpesan.
        kode_asing = [
            k for k in (value or '').split(',')
            if k and k not in self.ACCESSORIES
        ]
        if kode_asing:
            raise InvalidAccessoryError(
                f'Aksesori tidak dikenal: {", ".join(kode_asing)}.',
                details={'allowed': list(self.ACCESSORIES)}
            )
        self.__accessories = value
    accessories = synonym("_Rental__accessories", descriptor=property(get_accessories, set_accessories))
    
    __insurance           = db.Column("insurance", db.String(20), nullable=False, default='dasar')
    # Getter dan setter untuk atribut insurance.
    def get_insurance(self):
        return self.__insurance
    def set_insurance(self, value):
        # Asuransi tak dikenal sebelumnya dihitung Rp0 (celah harga). Sekarang ditolak.
        if value not in self.INSURANCES:
            raise InvalidInsuranceError(
                f'Asuransi "{value}" tidak dikenal.',
                details={'allowed': list(self.INSURANCES)}
            )
        self.__insurance = value
    insurance = synonym("_Rental__insurance", descriptor=property(get_insurance, set_insurance))
    
    __purpose             = db.Column("purpose", db.String(50), nullable=True)
    # Getter dan setter untuk atribut purpose.
    def get_purpose(self):
        return self.__purpose
    def set_purpose(self, value):
        self.__purpose = value
    purpose = synonym("_Rental__purpose", descriptor=property(get_purpose, set_purpose))
    
    __region              = db.Column("region", db.String(30), nullable=True)
    # Getter dan setter untuk atribut region.
    def get_region(self):
        return self.__region
    def set_region(self, value):
        self.__region = value
    region = synonym("_Rental__region", descriptor=property(get_region, set_region))
    
    __destination_city    = db.Column("destination_city", db.String(100), nullable=True)
    # Getter dan setter untuk atribut destination_city.
    def get_destination_city(self):
        return self.__destination_city
    def set_destination_city(self, value):
        self.__destination_city = value
    destination_city = synonym("_Rental__destination_city", descriptor=property(get_destination_city, set_destination_city))
    
    __pickup_location     = db.Column("pickup_location", db.String(100), nullable=True)
    # Getter dan setter untuk atribut pickup_location.
    def get_pickup_location(self):
        return self.__pickup_location
    def set_pickup_location(self, value):
        self.__pickup_location = value
    pickup_location = synonym("_Rental__pickup_location", descriptor=property(get_pickup_location, set_pickup_location))
    
    __return_location     = db.Column("return_location", db.String(100), nullable=True)
    # Getter dan setter untuk atribut return_location.
    def get_return_location(self):
        return self.__return_location
    def set_return_location(self, value):
        self.__return_location = value
    return_location = synonym("_Rental__return_location", descriptor=property(get_return_location, set_return_location))
    
    __special_request     = db.Column("special_request", db.Text, nullable=True)
    # Getter dan setter untuk atribut special_request.
    def get_special_request(self):
        return self.__special_request
    def set_special_request(self, value):
        self.__special_request = value
    special_request = synonym("_Rental__special_request", descriptor=property(get_special_request, set_special_request))


    # Dokumen yang diperlukan untuk penyewaan.

    __ktp_file            = db.Column("ktp_file", db.String(255), nullable=True)
    # Getter dan setter untuk atribut ktp_file.
    def get_ktp_file(self):
        return self.__ktp_file
    def set_ktp_file(self, value):
        self.__ktp_file = value
    ktp_file = synonym("_Rental__ktp_file", descriptor=property(get_ktp_file, set_ktp_file))
    
    __sim_file            = db.Column("sim_file", db.String(255), nullable=True)
    # Getter dan setter untuk atribut sim_file.
    def get_sim_file(self):
        return self.__sim_file
    def set_sim_file(self, value):
        self.__sim_file = value
    sim_file = synonym("_Rental__sim_file", descriptor=property(get_sim_file, set_sim_file))


    # ---- Denda keterlambatan ----
    # Selama kendaraan masih dipakai, denda dihitung LIVE (berjalan).
    # Saat kendaraan dikembalikan, nilainya DIKUNCI ke kolom di bawah ini
    # supaya tidak terus bertambah setelah mobil masuk garasi.

    __fine_days           = db.Column("fine_days", db.Integer, nullable=False, default=0)
    # Getter dan setter untuk atribut fine_days.
    def get_fine_days(self):
        return self.__fine_days
    def set_fine_days(self, value):
        self.__fine_days = value
    fine_days = synonym("_Rental__fine_days", descriptor=property(get_fine_days, set_fine_days))
    
    __fine_amount         = db.Column("fine_amount", db.Integer, nullable=False, default=0)
    # Getter dan setter untuk atribut fine_amount.
    def get_fine_amount(self):
        return self.__fine_amount
    def set_fine_amount(self, value):
        self.__fine_amount = value
    fine_amount = synonym("_Rental__fine_amount", descriptor=property(get_fine_amount, set_fine_amount))
    
    __fine_paid           = db.Column("fine_paid", db.Boolean, nullable=False, default=False)
    # Getter dan setter untuk atribut fine_paid.
    def get_fine_paid(self):
        return self.__fine_paid
    def set_fine_paid(self, value):
        self.__fine_paid = value
    fine_paid = synonym("_Rental__fine_paid", descriptor=property(get_fine_paid, set_fine_paid))



    # ═════════════════════════════════════════════════════════════════════════
    #                           [RELASI ANTAR-MODEL]
    # ═════════════════════════════════════════════════════════════════════════

    # Menghubungkan pesanan dengan pelanggan, kendaraan, dan sopir.
    user            = db.relationship('User', backref=db.backref('rentals', lazy=True))
    vehicle         = db.relationship('Vehicle', backref=db.backref('rentals', lazy=True))
    driver          = db.relationship('Driver', backref=db.backref('rentals', lazy=True))

    # [KOLEKSI - RELASI ORM]: relasi one-to-many dimuat sebagai LIST objek,
    # sudah diurutkan oleh database lewat order_by.
    # Menyimpan riwayat perubahan status pesanan.
    status_history = db.relationship(
        'RentalStatusHistory',
        back_populates='rental',
        cascade='all, delete-orphan',
        order_by='RentalStatusHistory.changed_at',
        lazy=True
    )

    # Menyimpan pengajuan pembatalan yang terkait dengan pesanan.
    cancellations = db.relationship(
        'RentalCancellation',
        back_populates='rental',
        cascade='all, delete-orphan',
        order_by='RentalCancellation.id',
        lazy=True
    )

    # Aturan bisnis pengingat & denda
    REMINDER_DAYS   = 3                         # pengingat mulai H-3 sebelum batas kembali
    FINE_ADMIN_FEE  = 50000                     # denda administrasi per hari keterlambatan
    # [KOLEKSI - TUPLE]: koordinat (lat, lng) bersifat tetap, jadi memakai tuple (immutable).
    TRACKING_START  = (-0.502106, 117.153709)   # titik awal tracking (Samarinda)



    # ═════════════════════════════════════════════════════════════════════════
    #                           [METHOD RENTAL]
    # ═════════════════════════════════════════════════════════════════════════
    
    @property
    def duration_days(self):
        # Durasi minimal dihitung satu hari.
        return max(1, (self.end_date - self.start_date).days)

    # [KOLEKSI - LIST COMPREHENSION]: teks "bantal,selimut" dipecah lalu disaring,
    # hanya kode yang terdaftar di dict ACCESSORIES yang dimasukkan ke list.
    @property
    def accessory_keys(self):
        # Mengambil kode aksesori yang valid dari data pesanan.
        return [
            k for k in (self.accessories or '').split(',')
            if k in self.ACCESSORIES]

    @property
    def vehicle_cost(self):
        # Dihitung oleh komponen biaya kendaraan.
        return _VEHICLE_COST.cost(self)

    @property
    def driver_cost(self):
        # Dihitung oleh komponen biaya sopir.
        return _DRIVER_COST.cost(self)

    @property
    def accessories_cost(self):
        # Dihitung oleh komponen biaya aksesori.
        return _ACCESSORIES_COST.cost(self)

    @property
    def insurance_cost(self):
        # Dihitung oleh komponen biaya asuransi.
        return _INSURANCE_COST.cost(self)

    # ABSTRAKSI:
    # Perhitungan total diserahkan kepada objek penghitung harga sewa.
    @property
    def total_price(self):
        return _RENTAL_PRICING.calculate_total(self)

    
    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [BATAS WAKTU PENYEWAAN ATURAN]
    # ──────────────────────────────────────────────────────────────────────────

#[OOP - ENKAPSULASI]: aturan "dibayar tapi tidak diambil" dibungkus di model, bukan di route.
    @property
    def is_pickup_expired(self):
        # Memeriksa apakah batas waktu pengambilan sudah lewat.
        return (
            self.status in (
                self.STATUS_MENUNGGU_KONFIRMASI,
                self.STATUS_PENGAMBILAN
            )
            and datetime.now() > self.return_deadline
        )
    
    @property
    def return_deadline(self):
        # Menggabungkan tanggal dan jam pengembalian menjadi satu waktu.
        try:
            jam = datetime.strptime(self.return_time or '10:00', '%H:%M').time()
        except ValueError:
            # Properti ini dipakai di setiap request dan template, jadi sengaja TIDAK
            # raise: satu baris data rusak tidak boleh membuat seluruh situs error.
            # Validasi ketat dilakukan saat menulis (set_return_time). Di sini cukup dicatat.
            _log.warning('Jam pengembalian tidak valid pada pesanan %s: %r. Memakai 10:00.',
                        self.id, self.return_time)
            jam = datetime.strptime('10:00', '%H:%M').time()
        return datetime.combine(self.end_date, jam)

    @property
    def is_in_use(self):
        # Memeriksa apakah kendaraan sedang digunakan.
        return self.status == self.STATUS_DIPAKAI

    @property
    def time_remaining(self):
        # Menghitung sisa waktu sampai batas pengembalian.
        return self.return_deadline - datetime.now()

    @property
    def is_overdue(self):
        # Bernilai True jika kendaraan masih digunakan setelah batas waktu.
        return self.is_in_use and self.time_remaining.total_seconds() < 0

    @property
    def is_due_soon(self):
        # Memeriksa apakah waktu pengembalian sudah masuk periode pengingat.
        sisa = self.time_remaining.total_seconds()
        return (
            self.is_in_use
            and 0 <= sisa <= self.REMINDER_DAYS * 86400
        )

    @property
    def remaining_label(self):
        # Mengubah sisa waktu menjadi teks yang ditampilkan di halaman.
        sisa = max(0, int(self.time_remaining.total_seconds()))
        hari, sisa = divmod(sisa, 86400)
        jam = sisa // 3600
        if hari and jam:
            return f'{hari} hari {jam} jam'
        if hari:
            return f'{hari} hari'
        return f'{jam} jam' if jam else 'kurang dari 1 jam'


    # ═════════════════════════════════════════════════════════════════════════
    #                    [METHOD RENTAL - PERHITUNGAN DENDA]
    # ═════════════════════════════════════════════════════════════════════════

    @property
    def fine_per_day(self):
        # Denda harian terdiri dari harga kendaraan dan biaya administrasi.
        if self.vehicle is None:
            raise EntityNotFoundError('Kendaraan pada pesanan ini tidak ditemukan.')
        return self.vehicle.price_per_day + self.FINE_ADMIN_FEE

    def _late_days_at(self, moment):
        # Keterlambatan sebagian hari tetap dihitung satu hari.
        telat = (moment - self.return_deadline).total_seconds()
        return math.ceil(telat / 86400) if telat > 0 else 0

    @property
    def late_days(self):
        # Saat kendaraan masih digunakan, hitung keterlambatan secara langsung.
        if self.is_in_use:
            return self._late_days_at(datetime.now())
        # Jika sudah tidak digunakan, ambil jumlah hari yang tersimpan.
        return self.fine_days or 0

    @property
    def active_fine(self):
        # Menghitung denda berjalan atau mengambil denda yang sudah disimpan.
        if self.is_in_use:
            return self.late_days * self.fine_per_day
        return self.fine_amount or 0

    @property
    def has_fine(self):
        # Memeriksa apakah pesanan memiliki denda.
        return self.active_fine > 0

    @property
    def final_total_price(self):
        # Total akhir terdiri dari biaya sewa dan denda.
        return self.total_price + self.active_fine

    def lock_fine(self):
        # Menyimpan jumlah hari dan total denda saat kendaraan dikembalikan.
        self.fine_days = self._late_days_at(datetime.now())
        self.fine_amount = self.fine_days * self.fine_per_day
        if self.fine_amount == 0:
            self.fine_paid = False


    # ═════════════════════════════════════════════════════════════════════════
    #                    [METHOD RENTAL - PERUBAHAN STATUS]
    # ═════════════════════════════════════════════════════════════════════════

    # [OOP - ENKAPSULASI & STATE TRANSITION]:
    # Menyediakan method terpusat untuk mengubah status pesanan beserta
    # proses terkait, seperti pembaruan lokasi kendaraan, perhitungan
    # denda, dan pencatatan riwayat perubahan status.
    def change_status(self, new_status):
        # Mengubah status sekaligus menjalankan proses yang terkait.
        # Status yang tidak dikenal adalah kesalahan pemanggil, bukan no-op: raise.
        if new_status not in self.ALL_STATUS:
            raise InvalidStatusTransitionError(
                f'Status "{new_status}" tidak dikenal.',
                details={'allowed': self.ALL_STATUS}
            )
        # Status yang sama tetap dianggap no-op (mengembalikan None) seperti semula.
        if new_status == self.status:
            return None

        # Perpindahan dari/ke "Sedang Dipakai" mengubah lokasi kendaraan, jadi kendaraan
        # harus ada. Dicek di awal sebelum ada atribut yang diubah.
        if self.vehicle is None and self.STATUS_DIPAKAI in (new_status, self.status):
            raise EntityNotFoundError('Kendaraan pada pesanan ini tidak ditemukan.')

        old_status = self.status

        # Pembayaran dianggap lunas saat kendaraan masuk tahap pengambilan.
        if new_status == self.STATUS_PENGAMBILAN:
            self.payment_status = 'Lunas'
    
        # Saat kendaraan mulai digunakan, aktifkan lokasi awal dan reset denda.
        if new_status == self.STATUS_DIPAKAI:
            self.vehicle.current_lat, self.vehicle.current_lng = self.TRACKING_START
            self.fine_days, self.fine_amount, self.fine_paid = 0, 0, False
        elif old_status == self.STATUS_DIPAKAI:
            # Hentikan pelacakan saat kendaraan tidak lagi digunakan.
            self.vehicle.current_lat = None
            self.vehicle.current_lng = None
            
            if new_status == self.STATUS_BATAL:
                self.fine_days, self.fine_amount, self.fine_paid = 0, 0, False
            else:
                self.lock_fine()

        # Hapus alasan pembatalan jika pesanan diaktifkan kembali.
        if old_status == self.STATUS_BATAL and new_status != self.STATUS_BATAL:
            self.cancellation_reason = None

        # Simpan status terbaru.
        self.status = new_status

        # Catat waktu perubahan status.
        self.status_history.append(
            RentalStatusHistory(
                old_status=old_status,
                new_status=new_status,
                changed_at=datetime.now()
            )
        )

        return old_status
    
    # [OOP - ENKAPSULASI & ABSTRAKSI STATUS PEMBATALAN]
    # menyembunyikan logika pengecekan status yang bisa dibatalkan.
    def can_cancel(self):
        return self.status in self.STATUS_BISA_BATAL

    # [OOP - ENKAPSULASI & ABSTRAKSI STATUS PEMBATALAN]
    # menyembunyikan logika pengecekan status yang bisa dibatalkan.
    def allowed_admin_statuses(self):
        """Status tujuan yang boleh dipilih admin (di luar status saat ini)."""
        opsi = []
        nxt = self.ALUR_STATUS.get(self.status)
        if nxt:
            opsi.append(nxt)
        if self.can_cancel():
            opsi.append(self.STATUS_BATAL)
        return opsi

    def can_admin_change_to(self, new_status):
        return new_status in self.allowed_admin_statuses()

    # [OOP - ENKAPSULASI & ASOSIASI OBJEK (OBJECT ASSOCIATION)]
    # Properti terenkapsulasi untuk mengambil objek RentalCancellation terbaru
    # dari relasi one-to-many (cancellations) tanpa mengekspos logika pengurutan
    # secara berulang di layer controller maupun template.
    # [KOLEKSI - LAMBDA]: max() dengan key=lambda mencari objek dengan id terbesar
    # dari koleksi cancellations (pembatalan paling baru).
    @property
    def latest_cancellation(self):
        if not self.cancellations:
            return None
        return max(self.cancellations, key=lambda c: c.id or 0)

    # [OOP - ENKAPSULASI & ABSTRAKSI STATUS PEMBATALAN]
    # Menyembunyikan detail pengecekan state permohonan pembatalan pelanggan
    # yang masih menunggu keputusan (persetujuan/penolakan) dari Admin.
    @property
    def has_pending_cancellation(self):
        latest = self.latest_cancellation
        return (
            latest is not None
            and latest.initiated_by == 'customer'
            and latest.status == RentalCancellation.STATUS_DIAJUKAN
        )

    # [OOP - ENKAPSULASI & ABSTRAKSI STATUS REFUND]
    # Menentukan apakah pesanan yang telah dibatalkan masih membutuhkan
    # konfirmasi pengembalian dana (refund) dari pihak Admin.
    @property
    def needs_refund(self):
        latest = self.latest_cancellation
        return (
            self.status == self.STATUS_BATAL
            and latest is not None
            and latest.refund_amount is not None
            and latest.refunded_at is None
            and latest.status in (
                RentalCancellation.STATUS_DISETUJUI,
                RentalCancellation.STATUS_MENUNGGU_REFUND,
            )
        )

    # [OOP - ENKAPSULASI & ABSTRAKSI STATUS REFUND]
    # Memeriksa apakah proses pengembalian dana (refund) untuk pesanan ini
    # telah diselesaikan dan dikonfirmasi oleh Admin.
    @property
    def is_refunded(self):
        latest = self.latest_cancellation
        return (
            latest is not None
            and latest.refunded_at is not None
            and latest.status == RentalCancellation.STATUS_DANA_DIKEMBALIKAN
        )



# ═════════════════════════════════════════════════════════════
#   F.   |   HISTORY PESANAN MODEL (HISTORY MODEL)
# ═════════════════════════════════════════════════════════════

# Menyimpan catatan setiap perubahan status pesanan.
class RentalStatusHistory(db.Model):
    


    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT RENTAL HISTORI]
    # ═════════════════════════════════════════════════════════════════════════


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA HISTORY]
    # ──────────────────────────────────────────────────────────────────────────

    __tablename__   = 'rental_status_history'

    __id              = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_RentalStatusHistory__id", descriptor=property(get_id, set_id))

    __rental_id       = db.Column("rental_id", db.Integer, db.ForeignKey('rental.id'), nullable=False, index=True)
    # Getter dan setter untuk atribut rental_id.
    def get_rental_id(self):
        return self.__rental_id
    def set_rental_id(self, value):
        self.__rental_id = value
    rental_id = synonym("_RentalStatusHistory__rental_id", descriptor=property(get_rental_id, set_rental_id))

    __old_status      = db.Column("old_status", db.String(50), nullable=True)
    # Getter dan setter untuk atribut old_status.
    def get_old_status(self):
        return self.__old_status
    def set_old_status(self, value):
        self.__old_status = value
    old_status = synonym("_RentalStatusHistory__old_status", descriptor=property(get_old_status, set_old_status))
    
    __new_status      = db.Column("new_status", db.String(50), nullable=False)
    # Getter dan setter untuk atribut new_status.
    def get_new_status(self):
        return self.__new_status
    def set_new_status(self, value):
        self.__new_status = value
    new_status = synonym("_RentalStatusHistory__new_status", descriptor=property(get_new_status, set_new_status))

    __changed_at      = db.Column("changed_at", db.DateTime, nullable=False, default=datetime.now, index=True)
    # Getter dan setter untuk atribut changed_at.
    def get_changed_at(self):
        return self.__changed_at
    def set_changed_at(self, value):
        self.__changed_at = value
    changed_at = synonym("_RentalStatusHistory__changed_at", descriptor=property(get_changed_at, set_changed_at))

    # Menghubungkan riwayat dengan pesanan yang berubah status.
    rental = db.relationship('Rental', back_populates='status_history')



# ═════════════════════════════════════════════════════════════
#   H.   |   RENTAL CANCELLATION MODEL
# ═════════════════════════════════════════════════════════════

# Menyimpan pengajuan pembatalan dan proses pengembalian dana.
class RentalCancellation(db.Model):



    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT RENTAL CANCELLATION]
    # ═════════════════════════════════════════════════════════════════════════
    

    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA RENTAL CANCELLATION]
    # ──────────────────────────────────────────────────────────────────────────

    __tablename__               = 'rental_cancellation'

    # Status yang digunakan selama proses pembatalan.
    STATUS_DIAJUKAN             = 'Pembatalan Diajukan'
    STATUS_DISETUJUI            = 'Pembatalan Disetujui'
    STATUS_DITOLAK              = 'Pembatalan Ditolak'
    STATUS_MENUNGGU_REFUND      = 'Menunggu Pengembalian Dana'
    STATUS_DANA_DIKEMBALIKAN    = 'Dana Dikembalikan'

    __id = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_RentalCancellation__id", descriptor=property(get_id, set_id))

    __rental_id = db.Column("rental_id", db.Integer, db.ForeignKey('rental.id'), nullable=False, index=True)
    # Getter dan setter untuk atribut rental_id.
    def get_rental_id(self):
        return self.__rental_id
    def set_rental_id(self, value):
        self.__rental_id = value
    rental_id = synonym("_RentalCancellation__rental_id", descriptor=property(get_rental_id, set_rental_id))

    # Alasan pembatalan yang disampaikan oleh pihak pengaju.
    __reason = db.Column("reason", db.String(500), nullable=False )
    # Getter dan setter untuk atribut reason.
    def get_reason(self):
        return self.__reason
    def set_reason(self, value):
        # Kolom wajib diisi (nullable=False), tetapi string kosong lolos dari database.
        if not isinstance(value, str) or not value.strip():
            raise InputValidationError('Alasan pembatalan wajib diisi.')
        if len(value) > 500:
            raise InputValidationError('Alasan pembatalan maksimal 500 karakter.')
        self.__reason = value
    reason = synonym("_RentalCancellation__reason", descriptor=property(get_reason, set_reason))

    # Menandai pihak yang mengajukan pembatalan.
    __initiated_by = db.Column("initiated_by", db.String(20), nullable=False)
    # Getter dan setter untuk atribut initiated_by.
    def get_initiated_by(self):
        return self.__initiated_by
    def set_initiated_by(self, value):
        # Hanya tiga pihak yang boleh mengajukan pembatalan.
        if value not in ('customer', 'admin', 'system'):
            raise InputValidationError(f'Pengaju pembatalan "{value}" tidak dikenal.')
        self.__initiated_by = value
    initiated_by = synonym("_RentalCancellation__initiated_by", descriptor=property(get_initiated_by, set_initiated_by))

    __status = db.Column("status", db.String(50), nullable=False, default=STATUS_DIAJUKAN)
    # Getter dan setter untuk atribut status.
    def get_status(self):
        return self.__status
    def set_status(self, value):
        # Status harus salah satu dari lima konstanta di atas.
        if value not in (
            self.STATUS_DIAJUKAN, self.STATUS_DISETUJUI, self.STATUS_DITOLAK,
            self.STATUS_MENUNGGU_REFUND, self.STATUS_DANA_DIKEMBALIKAN,
        ):
            raise InvalidStatusTransitionError(f'Status pembatalan "{value}" tidak dikenal.')
        self.__status = value
    status = synonym("_RentalCancellation__status", descriptor=property(get_status, set_status))


    # Waktu pengajuan dan keputusan pembatalan:

    __requested_at = db.Column("requested_at", db.DateTime, nullable=True)
    # Getter dan setter untuk atribut requested_at.
    def get_requested_at(self):
        return self.__requested_at
    def set_requested_at(self, value):
        self.__requested_at = value
    requested_at = synonym("_RentalCancellation__requested_at", descriptor=property(get_requested_at, set_requested_at))
    
    __approved_at = db.Column("approved_at", db.DateTime, nullable=True)
    # Getter dan setter untuk atribut approved_at.
    def get_approved_at(self):
        return self.__approved_at
    def set_approved_at(self, value):
        self.__approved_at = value
    approved_at = synonym("_RentalCancellation__approved_at", descriptor=property(get_approved_at, set_approved_at))
    
    __rejected_at = db.Column("rejected_at", db.DateTime, nullable=True)
    # Getter dan setter untuk atribut rejected_at.
    def get_rejected_at(self):
        return self.__rejected_at
    def set_rejected_at(self, value):
        self.__rejected_at = value
    rejected_at = synonym("_RentalCancellation__rejected_at", descriptor=property(get_rejected_at, set_rejected_at))
    
    __cancelled_at = db.Column("cancelled_at", db.DateTime,nullable=True)
    # Getter dan setter untuk atribut cancelled_at.
    def get_cancelled_at(self):
        return self.__cancelled_at
    def set_cancelled_at(self, value):
        self.__cancelled_at = value
    cancelled_at = synonym("_RentalCancellation__cancelled_at", descriptor=property(get_cancelled_at, set_cancelled_at))


    # Waktu dana dikembalikan kepada pelanggan:

    __refunded_at = db.Column("refunded_at", db.DateTime, nullable=True)
    # Getter dan setter untuk atribut refunded_at.
    def get_refunded_at(self):
        return self.__refunded_at
    def set_refunded_at(self, value):
        self.__refunded_at = value
    refunded_at = synonym("_RentalCancellation__refunded_at", descriptor=property(get_refunded_at, set_refunded_at))


    # Jumlah dana yang perlu atau sudah dikembalikan:

    __refund_amount = db.Column("refund_amount", db.Integer, nullable=True)
    # Getter dan setter untuk atribut refund_amount.
    def get_refund_amount(self):
        return self.__refund_amount
    def set_refund_amount(self, value):
        # None berarti tidak ada refund. Selain itu harus angka dan tidak negatif.
        if value is not None:
            try:
                angka = int(value)
            except (TypeError, ValueError) as e:
                raise RefundNotEligibleError('Nominal refund harus berupa angka.') from e
            if angka < 0:
                raise RefundNotEligibleError('Nominal refund tidak boleh negatif.')
        self.__refund_amount = value
    refund_amount = synonym("_RentalCancellation__refund_amount", descriptor=property(get_refund_amount, set_refund_amount))

    # Catatan tambahan dari admin.
    __admin_note = db.Column("admin_note", db.Text, nullable=True)
    # Getter dan setter untuk atribut admin_note.
    def get_admin_note(self):
        return self.__admin_note
    def set_admin_note(self, value):
        self.__admin_note = value
    admin_note = synonym("_RentalCancellation__admin_note", descriptor=property(get_admin_note, set_admin_note))

    # Menghubungkan data pembatalan dengan pesanan terkait.
    rental = db.relationship('Rental', back_populates='cancellations')

    # ═════════════════════════════════════════════════════════════════════════
    #                [METHOD & PROPERTI OOP RENTAL CANCELLATION]
    # ═════════════════════════════════════════════════════════════════════════

    # [OOP - ENKAPSULASI STATE]
    # Properti terenkapsulasi untuk memeriksa apakah permohonan pembatalan
    # dari pelanggan masih menunggu persetujuan Admin.
    @property
    def is_pending(self):
        return (
            self.initiated_by == 'customer'
            and self.status == self.STATUS_DIAJUKAN
        )

    # [OOP - ENKAPSULASI STATE]
    # Properti terenkapsulasi untuk memeriksa apakah permohonan pembatalan
    # pelanggan telah ditolak oleh Admin.
    @property
    def is_rejected(self):
        return self.status == self.STATUS_DITOLAK

    # [OOP - ENKAPSULASI STATE REFUND]
    # Memeriksa apakah objek pembatalan ini membutuhkan konfirmasi
    # pengembalian dana oleh Admin.
    @property
    def needs_refund(self):
        return (
            self.refund_amount is not None
            and self.refunded_at is None
            and self.status in (
                self.STATUS_DISETUJUI,
                self.STATUS_MENUNGGU_REFUND,
            )
        )

    # [OOP - ENKAPSULASI STATE REFUND]
    # Memeriksa apakah dana refund pada pembatalan ini sudah dikembalikan.
    @property
    def is_refunded(self):
        return (
            self.refunded_at is not None
            and self.status == self.STATUS_DANA_DIKEMBALIKAN
        )

    # [OOP - ENKAPSULASI & STATE TRANSITION (BEHAVIOR METHOD)]
    # Mengenkapsulasi perubahan state saat Admin menyetujui permohonan
    # pembatalan yang diajukan oleh pelanggan.
    def approve(self, refund_amount=None, timestamp=None):
        # Guard state: hanya permohonan pelanggan yang masih menunggu yang boleh disetujui.
        # Tanpa ini, memanggil approve() dua kali akan menimpa timestamp dan status diam-diam.
        if not self.is_pending:
            raise CancellationNotAllowedError('Permohonan ini tidak lagi menunggu persetujuan.')
        waktu = timestamp or datetime.now()
        self.approved_at = waktu
        self.cancelled_at = waktu
        # Nominal divalidasi oleh set_refund_amount (angka, tidak negatif).
        self.refund_amount = refund_amount
        self.status = (
            self.STATUS_MENUNGGU_REFUND
            if refund_amount is not None
            else self.STATUS_DISETUJUI
        )

    # [OOP - ENKAPSULASI & STATE TRANSITION (BEHAVIOR METHOD)]
    # Mengenkapsulasi perubahan state saat Admin menolak permohonan
    # pembatalan pelanggan beserta catatan alasan penolakan (admin_note).
    def reject(self, admin_note=None, timestamp=None):
        # Guard state yang sama dengan approve().
        if not self.is_pending:
            raise CancellationNotAllowedError('Permohonan ini tidak lagi dapat ditolak.')
        waktu = timestamp or datetime.now()
        self.rejected_at = waktu
        self.status = self.STATUS_DITOLAK
        self.admin_note = (admin_note or '').strip() or None

    # [OOP - ENKAPSULASI & STATE TRANSITION (BEHAVIOR METHOD)]
    # Mengenkapsulasi perubahan state saat Admin mengonfirmasi bahwa dana
    # refund telah dikembalikan kepada pelanggan.
    def mark_refunded(self, nominal=None, timestamp=None):
        # Refund tidak boleh dicatat dua kali.
        if self.refunded_at is not None or self.status == self.STATUS_DANA_DIKEMBALIKAN:
            raise RefundNotEligibleError('Dana untuk pembatalan ini sudah dikembalikan.')
        # Refund hanya untuk pembatalan yang sudah disetujui.
        if self.status not in (self.STATUS_DISETUJUI, self.STATUS_MENUNGGU_REFUND):
            raise RefundNotEligibleError(
                'Refund hanya bisa dicatat untuk pembatalan yang sudah disetujui.'
            )
        # Harus ada nominal yang dikembalikan, dari argumen atau dari data persetujuan.
        if nominal is None and self.refund_amount is None:
            raise RefundNotEligibleError('Tidak ada dana yang perlu dikembalikan.')
        waktu = timestamp or datetime.now()
        if nominal is not None:
            try:
                nominal = int(nominal)
            except (TypeError, ValueError) as e:
                raise RefundNotEligibleError('Nominal refund harus berupa angka.') from e
            if nominal <= 0:
                raise RefundNotEligibleError('Nominal refund harus lebih dari 0.')
            # Tidak boleh mengembalikan lebih dari yang disetujui saat pembatalan.
            if self.refund_amount is not None and nominal > self.refund_amount:
                raise RefundNotEligibleError(
                    'Nominal refund melebihi dana yang disetujui.',
                    details={'max': self.refund_amount}
                )
            self.refund_amount = nominal
        self.refunded_at = waktu
        self.status = self.STATUS_DANA_DIKEMBALIKANN

    # [OOP - ENKAPSULASI LOGIKA PEMBENTUKAN TIMELINE]
    # Menyusun tahapan timeline pembatalan berdasarkan pihak pengaju,
    # status pembatalan, dan kondisi pengembalian dana.
    # [KOLEKSI - LIST BERISI TUPLE]: setiap tahap = tuple (ikon, label, waktu) yang tetap,
    # ditampung di list karena tahapnya berurutan dan jumlahnya bisa bertambah (append).
    @property
    def timeline_steps(self):
        """Menyusun timeline berdasarkan aktor, keputusan, dan status refund."""
        if self.is_rejected:
            return [
                ('fa-file-circle-plus', 'Pembatalan Diajukan', self.requested_at),
                ('fa-circle-xmark', 'Pembatalan Ditolak', self.rejected_at),
            ]

        steps = [
            ('fa-file-circle-plus', 'Pembatalan Diajukan',
             self.requested_at or self.cancelled_at),
        ]

        if self.initiated_by == 'customer':
            # Pengajuan pelanggan harus menampilkan keputusan admin.
            if self.approved_at:
                label_keputusan = (
                    'Menunggu Pengembalian Dana'
                    if self.refund_amount is not None
                    else 'Pembatalan Disetujui'
                )
                steps.append(('fa-circle-check', label_keputusan, self.approved_at))
            elif self.status == self.STATUS_MENUNGGU_REFUND:
                steps.append(('fa-wallet', 'Menunggu Pengembalian Dana', self.cancelled_at))
        elif self.initiated_by in ('admin', 'system'):
            # Pembatalan langsung admin/sistem tidak melewati tahap persetujuan.
            if self.refund_amount is not None:
                steps.append(('fa-wallet', 'Menunggu Pengembalian Dana', self.cancelled_at))
            else:
                steps[0] = (
                    'fa-ban',
                    'Pembatalan Diajukan',
                    self.requested_at or self.cancelled_at
                )

        if self.refund_amount is not None:
            steps.append((
                'fa-wallet',
                'Dana Dikembalikan',
                self.refunded_at
            ))

        return steps

    # Menghitung jumlah tahapan timeline yang sudah memiliki timestamp.
    @property
    def completed_steps_count(self):
        return sum(1 for _, _, waktu in self.timeline_steps if waktu is not None)



# ═════════════════════════════════════════════════════════════
#   I.   |   REVIEW MODEL
# ═════════════════════════════════════════════════════════════

# Menyimpan ulasan pelanggan terhadap kendaraan.
class Review(db.Model):



    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT REVIEW]
    # ═════════════════════════════════════════════════════════════════════════
    
    
    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA REVIEW]
    # ──────────────────────────────────────────────────────────────────────────

    __id          = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_Review__id", descriptor=property(get_id, set_id))
    
    __user_id     = db.Column("user_id", db.Integer, db.ForeignKey('user.id'), nullable=False)
    # Getter dan setter untuk atribut user_id.
    def get_user_id(self):
        return self.__user_id
    def set_user_id(self, value):
        self.__user_id = value
    user_id = synonym("_Review__user_id", descriptor=property(get_user_id, set_user_id))
    
    __vehicle_id  = db.Column("vehicle_id", db.Integer, db.ForeignKey('vehicle.id'), nullable=False)
    # Getter dan setter untuk atribut vehicle_id.
    def get_vehicle_id(self):
        return self.__vehicle_id
    def set_vehicle_id(self, value):
        self.__vehicle_id = value
    vehicle_id = synonym("_Review__vehicle_id", descriptor=property(get_vehicle_id, set_vehicle_id))

    __rental_id = db.Column("rental_id", db.Integer, db.ForeignKey("rental.id"), nullable=True)
    def get_rental_id(self):
        return self.__rental_id
    def set_rental_id(self, value):
        self.__rental_id = value
    rental_id = synonym("_Review__rental_id", descriptor=property(get_rental_id, set_rental_id))


    # Nilai ulasan menggunakan skala 1 sampai 5:

    __rating      = db.Column("rating", db.Integer, nullable=False)   # 1 sampai 5
    # Getter dan setter untuk atribut rating.
    def get_rating(self):
        return self.__rating
    def set_rating(self, value):
        # Rating kendaraan harus bilangan bulat 1-5 (kolom bertipe Integer).
        self.__rating = _cek_rating(value, 'Rating kendaraan')
    rating = synonym("_Review__rating", descriptor=property(get_rating, set_rating))

    # Rating sopir menggunakan skala 1 sampai 5.
    # Kosong jika penyewaan tidak menggunakan sopir.
    __rating_driver = db.Column("rating_driver", db.Integer, nullable=True)
    # Getter dan setter untuk atribut rating_driver.
    def get_rating_driver(self):
        return self.__rating_driver
    def set_rating_driver(self, value):
        # Rating sopir boleh kosong (None) jika pesanan tanpa sopir.
        self.__rating_driver = _cek_rating(value, 'Rating sopir', boleh_kosong=True)
    rating_driver = synonym("_Review__rating_driver", descriptor=property(get_rating_driver, set_rating_driver))

    __comment     = db.Column("comment", db.Text, nullable=True)
    # Getter dan setter untuk atribut comment.
    def get_comment(self):
        return self.__comment
    def set_comment(self, value):
        self.__comment = value
    comment = synonym("_Review__comment", descriptor=property(get_comment, set_comment))
    
    __created_at  = db.Column("created_at", db.DateTime, nullable=False, default=datetime.now)
    # Getter dan setter untuk atribut created_at.
    def get_created_at(self):
        return self.__created_at
    def set_created_at(self, value):
        self.__created_at = value
    created_at = synonym("_Review__created_at", descriptor=property(get_created_at, set_created_at))

    # Menghubungkan ulasan dengan pelanggan dan kendaraan.
    user        = db.relationship('User', backref=db.backref('reviews', lazy=True))
    vehicle     = db.relationship('Vehicle', backref=db.backref('reviews', lazy=True))
    rental      = db.relationship('Rental', backref=db.backref('reviews', lazy=True))


# ═════════════════════════════════════════════════════════════
#   J.   |   NOTIFICATION MODEL
# ═════════════════════════════════════════════════════════════

# Menyimpan notifikasi dan informasi tampilannya di website.
class Notification(db.Model):



    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT REVIEW]
    # ═════════════════════════════════════════════════════════════════════════


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  [DATA REVIEW]
    # ──────────────────────────────────────────────────────────────────────────

    __id          = db.Column("id", db.Integer, primary_key=True)
    # Getter dan setter untuk atribut id.
    def get_id(self):
        return self.__id
    def set_id(self, value):
        self.__id = value
    id = synonym("_Notification__id", descriptor=property(get_id, set_id))
    
    __user_id     = db.Column("user_id", db.Integer, db.ForeignKey('user.id'), nullable=False)
    # Getter dan setter untuk atribut user_id.
    def get_user_id(self):
        return self.__user_id
    def set_user_id(self, value):
        self.__user_id = value
    user_id = synonym("_Notification__user_id", descriptor=property(get_user_id, set_user_id))
    
    __rental_id   = db.Column("rental_id", db.Integer, db.ForeignKey('rental.id'), nullable=False)
    # Getter dan setter untuk atribut rental_id.
    def get_rental_id(self):
        return self.__rental_id
    def set_rental_id(self, value):
        self.__rental_id = value
    rental_id = synonym("_Notification__rental_id", descriptor=property(get_rental_id, set_rental_id))
    
    __title       = db.Column("title", db.String(100), nullable=False)
    # Getter dan setter untuk atribut title.
    def get_title(self):
        return self.__title
    def set_title(self, value):
        self.__title = value
    title = synonym("_Notification__title", descriptor=property(get_title, set_title))
    
    __message     = db.Column("message", db.Text, nullable=False)
    # Getter dan setter untuk atribut message.
    def get_message(self):
        return self.__message
    def set_message(self, value):
        self.__message = value
    message = synonym("_Notification__message", descriptor=property(get_message, set_message))


    # Status sebelum dan sesudah perubahan:

    __old_status  = db.Column("old_status", db.String(50), nullable=True)
    # Getter dan setter untuk atribut old_status.
    def get_old_status(self):
        return self.__old_status
    def set_old_status(self, value):
        self.__old_status = value
    old_status = synonym("_Notification__old_status", descriptor=property(get_old_status, set_old_status))
    
    __new_status  = db.Column("new_status", db.String(50), nullable=False)
    # Getter dan setter untuk atribut new_status.
    def get_new_status(self):
        return self.__new_status
    def set_new_status(self, value):
        self.__new_status = value
    new_status = synonym("_Notification__new_status", descriptor=property(get_new_status, set_new_status))
    
    __is_read     = db.Column("is_read", db.Boolean, nullable=False, default=False)
    # Getter dan setter untuk atribut is_read.
    def get_is_read(self):
        return self.__is_read
    def set_is_read(self, value):
        self.__is_read = value
    is_read = synonym("_Notification__is_read", descriptor=property(get_is_read, set_is_read))

    __created_at  = db.Column("created_at", db.DateTime, nullable=False, default=datetime.now )
    # Getter dan setter untuk atribut created_at.
    def get_created_at(self):
        return self.__created_at
    def set_created_at(self, value):
        self.__created_at = value
    created_at = synonym("_Notification__created_at", descriptor=property(get_created_at, set_created_at))

    # Jenis notifikasi untuk perubahan status dan pengingat.
    CATEGORY_STATUS     = 'status'
    CATEGORY_REMINDER   = 'reminder'
    CATEGORY_OVERDUE    = 'overdue'
    CATEGORY_FINE       = 'fine'

    # Jenis notifikasi pembayaran.
    CATEGORY_PAYMENT_1H         = 'payment_1h'
    CATEGORY_PAYMENT_30M        = 'payment_30m'
    CATEGORY_PAYMENT_CANCELLED  = 'payment_cancelled'
    CATEGORY_PICKUP_EXPIRED     = 'pickup_expired'

    # Jenis notifikasi pengembalian kendaraan.
    CATEGORY_RETURN_24H = 'return_24h'
    CATEGORY_RETURN_3H  = 'return_3h'

    __category    = db.Column("category", db.String(20), nullable=False, default=CATEGORY_STATUS )
    # Getter dan setter untuk atribut category.
    def get_category(self):
        return self.__category
    def set_category(self, value):
        self.__category = value
    category = synonym("_Notification__category", descriptor=property(get_category, set_category))

    # Menghubungkan notifikasi dengan akun dan pesanan.
    user = db.relationship('User', backref=db.backref('notifications', lazy=True))
    rental = db.relationship('Rental', backref=db.backref('notifications', lazy=True))


    # ──────────────────────────────────────────────────────────────────────────
    # ↪  PENGATURAN TAMPILAN NOTIFIKASI
    # ──────────────────────────────────────────────────────────────────────────
    
    # [KOLEKSI - DICT PRIVATE]: kategori -> gaya tampilan. Dict menggantikan rantai if-elif
    # yang panjang; menambah kategori baru cukup menambah satu baris kunci.
    # Ikon dan warna teks untuk setiap jenis notifikasi.
    __STYLE = {
        CATEGORY_STATUS             : ('fa-solid fa-bell', 'tone-info'),
        CATEGORY_REMINDER           : ('fa-solid fa-clock', 'tone-warning'),
        CATEGORY_OVERDUE            : ('fa-solid fa-triangle-exclamation', 'tone-danger'),
        CATEGORY_FINE               : ('fa-solid fa-file-invoice-dollar', 'tone-danger'),
        CATEGORY_PAYMENT_1H         : ('fa-solid fa-credit-card', 'tone-warning'),
        CATEGORY_PAYMENT_30M        : ('fa-solid fa-hourglass-half', 'tone-warning'),
        CATEGORY_PAYMENT_CANCELLED  : ('fa-solid fa-ban', 'tone-danger'),
        CATEGORY_PICKUP_EXPIRED     : ('fa-solid fa-ban', 'tone-danger'),
        CATEGORY_RETURN_24H         : ('fa-solid fa-car-side', 'tone-info'),
        CATEGORY_RETURN_3H          : ('fa-solid fa-clock', 'tone-warning'),
    }

    # Class CSS untuk latar kartu notifikasi.
    __CARD_STYLE = {
        CATEGORY_STATUS             : 'card-status',
        CATEGORY_REMINDER           : 'card-rental',
        CATEGORY_OVERDUE            : 'card-rental',
        CATEGORY_FINE               : 'card-rental',
        CATEGORY_PAYMENT_1H         : 'card-payment',
        CATEGORY_PAYMENT_30M        : 'card-payment',
        CATEGORY_PAYMENT_CANCELLED  : 'card-payment',
        CATEGORY_PICKUP_EXPIRED     : 'card-rental',
        CATEGORY_RETURN_24H         : 'card-rental',
        CATEGORY_RETURN_3H          : 'card-rental',
    }

    # Label dan warna badge untuk setiap jenis notifikasi.
    __BADGE_STYLE = {
        CATEGORY_STATUS             : ('Status Pesanan', 'info'),
        CATEGORY_REMINDER           : ('Pengingat', 'warning'),
        CATEGORY_OVERDUE            : ('Denda', 'danger'),
        CATEGORY_FINE               : ('Denda', 'danger'),
        CATEGORY_PAYMENT_1H         : ('Pengingat Pembayaran', 'warning'),
        CATEGORY_PAYMENT_30M        : ('Segera Bayar', 'warning'),
        CATEGORY_PAYMENT_CANCELLED  : ('Dibatalkan', 'danger'),
        CATEGORY_PICKUP_EXPIRED     : ('Dibatalkan', 'danger'),
        CATEGORY_RETURN_24H         : ('Pengingat Pengembalian', 'info'),
        CATEGORY_RETURN_3H          : ('Segera Dikembalikan', 'warning'),
    }


    # ═════════════════════════════════════════════════════════════════════════
    #                    [METHOD NOTIFIKASI]
    # ═════════════════════════════════════════════════════════════════════════

    @property
    def is_manual_cancellation(self):
        # Memeriksa notifikasi pembatalan yang dilakukan user atau admin.
        return (
            self.category == self.CATEGORY_STATUS
            and self.new_status == Rental.STATUS_BATAL
        )

    @property
    def icon(self):
        # Pembatalan menggunakan ikon larangan.
        if self.is_manual_cancellation:
            return 'fa-solid fa-ban'

        return self.__STYLE.get(
            self.category,
            self.__STYLE[self.CATEGORY_STATUS]
        )[0]

    @property
    def tone(self):
        # Pembatalan menggunakan warna peringatan.
        if self.is_manual_cancellation:
            return 'tone-danger'

        return self.__STYLE.get(
            self.category,
            self.__STYLE[self.CATEGORY_STATUS]
        )[1]

    @property
    def card_tone(self):
        # Mengambil class kartu sesuai jenis notifikasi.
        if self.is_manual_cancellation:
            return 'card-rental'

        return self.__CARD_STYLE.get(
            self.category,
            self.__CARD_STYLE[self.CATEGORY_STATUS]
        )

    @property
    def badge_label(self):
        # Mengambil teks badge yang sesuai.
        if self.is_manual_cancellation:
            return 'Dibatalkan'

        return self.__BADGE_STYLE.get(
            self.category,
            self.__BADGE_STYLE[self.CATEGORY_STATUS]
        )[0]

    @property
    def badge_tone(self):
        # Mengambil warna badge yang sesuai.
        if self.is_manual_cancellation:
            return 'danger'

        return self.__BADGE_STYLE.get(
            self.category,
            self.__BADGE_STYLE[self.CATEGORY_STATUS]
        )[1]

    @staticmethod
    def _rp(n):
        # Mengubah angka menjadi format rupiah.
        return 'Rp{:,.0f}'.format(n).replace(',', '.')


    @classmethod
    def status_changed(cls, rental, old_status, cancelled_by=None):
         # Membuat pesan khusus jika pesanan dibatalkan oleh user atau admin.
        if (
            rental.status == Rental.STATUS_BATAL
            and cancelled_by in ('user', 'admin')
        ):
            alasan = (
                rental.cancellation_reason or 'Tidak dicantumkan'
            ).strip()

            title = (
                f'Pesanan Dibatalkan oleh {cancelled_by.title()}'
            )

            message = (
                f'Pesanan {rental.booking_code} dibatalkan '
                f'oleh {cancelled_by} dengan alasan {alasan}. '
                'Untuk pengembalian dana, silakan hubungi admin '
                'melalui halaman detail pesanan.'
            )
        else:
            # Pesan umum untuk perubahan status pesanan.
            title = 'Status Pesanan Diperbarui'
            message = (
                f'Status pesanan {rental.booking_code} berubah dari '
                f'"{old_status}" menjadi "{rental.status}".'
            )

            if rental.status == Rental.STATUS_BATAL and rental.cancellation_reason:
                message += f' Alasan: {rental.cancellation_reason}'

        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_STATUS,
            title=title,
            message=message,
            old_status=old_status,
            new_status=rental.status,
        )

    @classmethod
    def overdue_warning(cls, rental):
        # Membuat notifikasi ketika kendaraan terlambat dikembalikan,
        # termasuk informasi jumlah hari keterlambatan dan total denda.
        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_OVERDUE,
            title='Pengembalian Kendaraan Terlambat',
            message=(
                f'Pesanan {rental.booking_code} telah melewati '
                f'batas waktu pengembalian. '
                f'Keterlambatan: {rental.late_days} hari. '
                f'Total denda saat ini: {cls._rp(rental.active_fine)}.'
            ),
            old_status=rental.status,
            new_status=rental.status,
        )

    @classmethod
    def return_reminder(cls, rental):
        # Membuat notifikasi pengingat pengembalian kendaraan
        # berdasarkan sisa waktu yang tersedia sebelum batas pengembalian.
        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_REMINDER,
            title='Pengingat Pengembalian Kendaraan',
            message=(
                f'Pesanan {rental.booking_code} akan segera '
                f'mencapai batas waktu pengembalian. '
                f'Sisa waktu: {rental.remaining_label}.'
            ),
            old_status=rental.status,
            new_status=rental.status,
        )

# [OOP - FACTORY METHOD & ENKAPSULASI NOTIFIKASI]
    @classmethod
    def payment_reminder(cls, rental, category):
        # Membuat notifikasi pengingat pembayaran berdasarkan kategori
        # waktu yang diberikan, yaitu 1 jam atau 30 menit sebelum batas.
        if category == cls.CATEGORY_PAYMENT_1H:
            title = 'Pengingat Pembayaran'
            waktu = '1 jam'
        elif category == cls.CATEGORY_PAYMENT_30M:
            title = 'Segera Lakukan Pembayaran'
            waktu = '30 menit'
        else:
            raise ValueError('Kategori pengingat pembayaran tidak valid.')

        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=category,
            title=title,
            message=(
                f'Pembayaran pesanan {rental.booking_code} '
                f'belum diselesaikan. Silakan lakukan pembayaran '
                f'dalam waktu {waktu} agar pesanan tidak dibatalkan.'
            ),
            old_status=rental.status,
            new_status=rental.status,
        )

    @classmethod
    def return_deadline_reminder(cls, rental, category):
        # Membuat notifikasi pengingat batas waktu pengembalian
        # sesuai kategori, yaitu 24 jam atau 3 jam sebelum tenggat.
        if category == cls.CATEGORY_RETURN_24H:
            title = 'Pengingat Pengembalian Kendaraan'
            waktu = '24 jam'
        elif category == cls.CATEGORY_RETURN_3H:
            title = 'Segera Kembalikan Kendaraan'
            waktu = '3 jam'
        else:
            raise ValueError('Kategori pengingat pengembalian tidak valid.')

        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=category,
            title=title,
            message=(
                f'Pesanan {rental.booking_code} mendekati '
                f'batas waktu pengembalian. Pastikan kendaraan '
                f'dikembalikan dalam batas waktu yang tersisa, '
                f'yaitu sekitar {waktu}.'
            ),
            old_status=rental.status,
            new_status=rental.status,
        )

    @classmethod
    def fine_issued(cls, rental):
        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_FINE,
            title='Tagihan Denda Keterlambatan',
            message=(
                f'Kendaraan pesanan {rental.booking_code} dikembalikan '
                f'terlambat {rental.fine_days} hari. Total denda: '
                f'{cls._rp(rental.fine_amount)}. Silakan selesaikan '
                f'pembayaran denda kepada admin.'
            ),
            old_status=rental.status,
            new_status=rental.status,
        )

# [OOP - FACTORY METHOD & ENKAPSULASI NOTIFIKASI]
    @classmethod
    def payment_cancelled(cls, rental, old_status=None):
        """Membuat notifikasi pembatalan otomatis akibat pembayaran kedaluwarsa."""
        deadline = rental.created_at + timedelta(hours=24)
        batas = deadline.strftime('%d-%m-%Y pukul %H:%M')

        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_PAYMENT_CANCELLED,
            title='Pesanan Dibatalkan karena Belum Dibayar',
            message=(
                f'Pesanan {rental.booking_code} dibatalkan otomatis karena '
                'pembayaran tidak diselesaikan dalam 24 jam sejak pemesanan. '
                f'Batas pembayaran: {batas}.'
            ),
            old_status=old_status or Rental.STATUS_MENUNGGU_BAYAR,
            new_status=Rental.STATUS_BATAL,
        )

# [OOP - FACTORY METHOD & ENKAPSULASI NOTIFIKASI]
    @classmethod
    def pickup_expired(cls, rental, old_status=None):
        """Membuat notifikasi pembatalan otomatis karena kendaraan tidak diambil."""
        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_PICKUP_EXPIRED,
            title='Pesanan Dibatalkan karena Kendaraan Tidak Diambil',
            message=(
                f'Pesanan {rental.booking_code} dibatalkan otomatis karena '
                'kendaraan tidak diambil hingga masa sewa berakhir. '
                'Silakan hubungi admin untuk informasi lebih lanjut.'
            ),
            old_status=old_status or rental.status,
            new_status=Rental.STATUS_BATAL,
        )

    # [OOP - FACTORY METHOD & ENKAPSULASI NOTIFIKASI]
    # Membuat objek Notification saat permohonan pembatalan pelanggan ditolak Admin.
    @classmethod
    def cancellation_rejected(cls, rental, cancellation):
        catatan = (
            f' Catatan admin: {cancellation.admin_note}'
            if cancellation and cancellation.admin_note
            else ''
        )
        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_STATUS,
            title='Permohonan Pembatalan Ditolak',
            message=(
                f'Permohonan pembatalan untuk pesanan {rental.booking_code} '
                f'ditolak oleh admin. Status pesanan tetap "{rental.status}".'
                f'{catatan}'
            ),
            old_status=rental.status,
            new_status=rental.status,
        )

    # [OOP - FACTORY METHOD & ENKAPSULASI NOTIFIKASI]
    # Membuat objek Notification saat Admin mengonfirmasi pengembalian dana (refund).
    @classmethod
    def refund_completed(cls, rental, cancellation):
        nominal_rp = cls._rp(cancellation.refund_amount or 0)
        return cls(
            user_id=rental.user_id,
            rental_id=rental.id,
            category=cls.CATEGORY_STATUS,
            title='Pengembalian Dana Selesai',
            message=(
                f'Pengembalian dana sebesar {nominal_rp} untuk pesanan '
                f'{rental.booking_code} telah selesai diproses oleh admin.'
            ),
            old_status=Rental.STATUS_BATAL,
            new_status=RentalCancellation.STATUS_DANA_DIKEMBALIKAN,
        )



# ═════════════════════════════════════════════════════════════
#   K.   |   FITUR PROFIL AKUN
# ═════════════════════════════════════════════════════════════
# MODEL TURUNAN USER (Kelola Pelanggan & Kelola Admin)
#
#   [OOP - DIAGRAM HIERARKI PEWARISAN (INHERITANCE)]:
#
#              db.Model
#                 |
#                User <-----+
#               /    \      |  ProfileMixin
#              /      \     +--------+
#             v        v             |
#         Customer    Admin <--------+
#                       |
#                       v
#                   SuperAdmin
#
# ═════════════════════════════════════════════════════════════

# Fitur profil ini digunakan bersama oleh Customer dan Admin.
class ProfileMixin:

    # Mengambil lokasi foto profil jika tersedia.
    @property
    def avatar_path(self):
        if self.profile_photo:
            return f"uploads/profil/{self.profile_photo}"
        return None

    # Mencari dokumen akun, lalu memeriksa pesanan jika belum ditemukan.
    def _document(self, label, attr):
        own = getattr(self, attr)
        if own:
            path = f"uploads/dokumen_akun/{own}"
            filename = own
        else:
            column = getattr(Rental, attr)
            rental = (Rental.query
                      .filter(Rental.user_id == self.id, column.isnot(None), column != '')
                      .order_by(Rental.created_at.desc())
                      .first())
            if rental is None:
                return {'label': label, 'path': None, 'is_pdf': False}
            filename = getattr(rental, attr)
            path = f"uploads/dokumen/{filename}"
        return {'label': label, 'path': path, 'is_pdf': filename.lower().endswith('.pdf')}

    @property
    def documents(self):
        # Menampilkan dokumen KTP dan SIM beserta lokasi filenya.
        return [
            self._document('KTP', 'ktp_file'),
            self._document('SIM', 'sim_file')
        ]



# ═════════════════════════════════════════════════════════════
#   L.   |   CUSTOMER MODEL
# ═════════════════════════════════════════════════════════════

# Customer mewarisi User dan menggunakan fitur profil dari ProfileMixin.
class Customer(ProfileMixin, User):
    

    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT CUSTOMER]
    # ═════════════════════════════════════════════════════════════════════════

    ROLE            = 'user'
    CODE_PREFIX     = 'PLG'
    __mapper_args__ = {'polymorphic_identity': ROLE}


    # ═════════════════════════════════════════════════════════════════════════
    #                           [METHOD CUSTOMER]
    # ═════════════════════════════════════════════════════════════════════════

    @property
    def code(self):
        # Kode akun pelanggan tetap tersedia untuk route dan template.
        return self.get_code()

    # POLIMORFISME:
    # Customer menggunakan awalan PLG untuk kode akunnya.
    def get_code(self):
        return f"{self.CODE_PREFIX}-{self.id:04d}"

    @property
    def rental_history(self):
        # Mengambil seluruh pesanan pelanggan dari yang terbaru.
        return (Rental.query
                .filter_by(user_id=self.id)
                .order_by(Rental.created_at.desc())
                .all())



# ═════════════════════════════════════════════════════════════
#   M.   |   ADMIN MODEL
# ═════════════════════════════════════════════════════════════

# Admin mewarisi User dan memiliki fitur profil yang sama dengan Customer
class Admin(ProfileMixin, User):
    

    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT ADMIN]
    # ═════════════════════════════════════════════════════════════════════════
    
    ROLE            = 'admin'
    CODE_PREFIX     = 'ADM'
    is_super_admin  = False
    __mapper_args__ = {'polymorphic_identity': ROLE}


    # ═════════════════════════════════════════════════════════════════════════
    #                           [METHOD CUSTOMER]
    # ═════════════════════════════════════════════════════════════════════════
    
    @property
    def code(self):
        # Kode akun admin tetap bisa digunakan oleh route dan template.
        return self.get_code()

    # POLIMORFISME:
    # Admin menggunakan awalan ADM untuk kode akunnya.
    def get_code(self):
        return f"{self.CODE_PREFIX}-{self.id:04d}-STAFF"



# ═════════════════════════════════════════════════════════════
#   N.   |   SUPERADMIN MODEL
# ═════════════════════════════════════════════════════════════

# SuperAdmin mewarisi Admin dan memiliki penanda hak akses tertinggi.
class SuperAdmin(Admin):


    # ═════════════════════════════════════════════════════════════════════════
    #                           [ATRIBUT SUPERADMIN]
    # ═════════════════════════════════════════════════════════════════════════
    
    ROLE            = 'superadmin'
    CODE_PREFIX     = 'SA'
    is_super_admin  = True
    __mapper_args__ = {'polymorphic_identity': ROLE}


    # ═════════════════════════════════════════════════════════════════════════
    #                           [METHOD SUPERADMIN]
    # ═════════════════════════════════════════════════════════════════════════
    
    # POLIMORFISME:
    # SuperAdmin mengubah hasil get_code() agar memakai awalan SA.
    def get_code(self):
        return f"{self.CODE_PREFIX}-{self.id:04d}-SUPER"



# ═════════════════════════════════════════════════════════════
#   TOTAL TRANSAKSI PELANGGAN (REAL TIME, TERSIMPAN DI DATABASE)
# ═════════════════════════════════════════════════════════════
# Setiap pesanan dibuat / diubah / dihapus, kolom user.total_transaction
# langsung dihitung ulang. Yang dihitung: pesanan sudah Lunas dan tidak Batal.
from sqlalchemy import event as _sa_event
from sqlalchemy.orm import Session as _SaSession


class TransactionTotalService:
    """Menghitung dan menyimpan total transaksi pelanggan."""

    @staticmethod
    def _sum_rentals(rentals):
        return int(sum(
            r.total_price for r in rentals
            if r.payment_status == 'Lunas' and r.status != Rental.STATUS_BATAL
        ))

    @classmethod
    def sync_with_connection(cls, connection, user_id):
        """Dipanggil dari event flush: memakai koneksi/transaksi yang sedang berjalan."""
        if not user_id:
            return
        with _SaSession(bind=connection) as tmp:
            rentals = tmp.query(Rental).filter(Rental.user_id == user_id).all()
            total = cls._sum_rentals(rentals)
        connection.execute(
            User.__table__.update().where(User.__table__.c.id == user_id)
            .values(total_transaction=total)
        )

    @classmethod
    def recalculate_all(cls):
        """Isi ulang total semua pelanggan (backfill data lama)."""
        for customer in Customer.query.all():
            customer.total_transaction = cls._sum_rentals(customer.rental_history)
        db.session.commit()


def _rental_total_listener(mapper, connection, rental):
    TransactionTotalService.sync_with_connection(connection, rental.user_id)


for _evt in ('after_insert', 'after_update', 'after_delete'):
    _sa_event.listen(Rental, _evt, _rental_total_listener)



# ═════════════════════════════════════════════════════════════
#   VALIDASI LINTAS-FIELD SAAT PESANAN BARU DISIMPAN
# ═════════════════════════════════════════════════════════════
# Aturan yang melibatkan beberapa field/objek tidak bisa dicek di setter, karena urutan
# pengisian field tidak terjamin (mis. end_date bisa diisi sebelum start_date).
# Maka dicek sekali di event before_flush, tepat sebelum pesanan BARU ditulis ke database.
# Jika melanggar, exception dilempar dari db.session.flush()/commit() dan di routes.py
# ditangani oleh simpan_perubahan() (rollback) lalu handler terpusat (pesan ke pengguna).
# Hanya pesanan baru (session.new) yang dicek, supaya data lama yang tidak sempurna
# tidak memblokir admin saat mengubah status.
def _validasi_rental_baru(session, flush_context, instances):
    for obj in list(session.new):
        if not isinstance(obj, Rental):
            continue

        # 1. Tanggal selesai tidak boleh sebelum tanggal mulai.
        if (
            obj.start_date is not None and obj.end_date is not None
            and obj.end_date < obj.start_date
        ):
            raise InvalidDateRangeError(
                'Tanggal selesai tidak boleh sebelum tanggal mulai.'
            )

        # 2. Kendaraan harus ada dan masih dioperasikan.
        # Objek pending belum otomatis memuat relasi, jadi ambil lewat id jika perlu.
        kendaraan = obj.vehicle or (
            session.get(Vehicle, obj.vehicle_id) if obj.vehicle_id else None
        )
        if kendaraan is None:
            raise EntityNotFoundError('Kendaraan pesanan tidak ditemukan.')
        if not kendaraan.is_active:
            raise VehicleUnavailableError('Kendaraan ini sedang tidak dioperasikan.')

        # 3. Aksesori harus cocok dengan jenis kendaraan (mis. helm hanya untuk motor).
        # Kode aksesori asing sudah ditolak oleh set_accessories().
        jenis = (kendaraan.vehicle_type or '').lower()
        tidak_cocok = [
            Rental.ACCESSORIES[k][0]
            for k in (obj.accessories or '').split(',')
            if k in Rental.ACCESSORY_TYPES and jenis not in Rental.ACCESSORY_TYPES[k]
        ]
        if tidak_cocok:
            raise InvalidAccessoryError(
                f'Aksesori tidak cocok untuk {jenis or "kendaraan ini"}: '
                f'{", ".join(tidak_cocok)}.'
            )


# Dipasang pada kelas Session sehingga berlaku untuk db.session.
_sa_event.listen(_SaSession, 'before_flush', _validasi_rental_baru)



# ═════════════════════════════════════════════════════════════
#   O.   |   KOLEKSI & GENERICS
# ═════════════════════════════════════════════════════════════
# Materi Pertemuan 12 (Koleksi dan Generics) diterapkan pada data KeSanaSini.
#
#   KOLEKSI  = WADAH  -> list (berurutan), tuple (tetap), set (unik), dict (kunci -> nilai)
#   GENERICS = LABEL WADAH -> kelas dengan parameter tipe (T, A, B) yang ditentukan saat dipakai
#
# Isi bagian ini:
#   1. Pasangan[A, B]        : kelas generik dua parameter tipe (wadah dua nilai).
#   2. KoleksiData[T]        : kelas generik satu parameter tipe; menyimpan objek di dict
#                              (kode -> objek), menolak kode ganda, cari/saring/urutkan.
#   3. RingkasanKendaraan    : contoh KESAMAAN objek (__eq__ + __hash__) dan
#                              URUTAN ALAMI (__lt__).
#   4. LaporanRental         : memakai semua koleksi + generics untuk laporan penyewaan.
#
# Catatan penting:
#   - Type hint generics di Python hanya PETUNJUK (dibaca manusia, VS Code, mypy),
#     TIDAK diperiksa saat program berjalan. Berbeda dengan Java yang diperiksa compiler.
#   - Kelas-kelas di bawah sengaja BUKAN db.Model. Model SQLAlchemy membaca anotasi tipe
#     sebagai kolom, dan id model masih None sebelum disimpan sehingga tidak aman dipakai
#     untuk __hash__. Karena itu kesamaan/urutan objek dibuat di kelas biasa.

# [GENERICS - TypeVar]: "variabel tipe", wadah kosong untuk sebuah tipe yang baru
# ditentukan saat kelas dipakai. Mirip <T>, <A, B> di Java.
T = TypeVar("T")
A = TypeVar("A")
B = TypeVar("B")


# ─────────────────────────────────────────────────────────────
# ↪  O.1  PASANGAN[A, B] - KELAS GENERIK DUA PARAMETER TIPE
# ─────────────────────────────────────────────────────────────
# [GENERICS]: satu kelas, banyak kegunaan.
#   Pasangan[str, int]                -> ("Toyota Avanza", 12)
#   Pasangan[RingkasanKendaraan, int] -> (objek kendaraan, jumlah disewa)
# Analogi: toples berlabel. Bentuk toplesnya sama, labelnya (tipe isi) yang berbeda.
class Pasangan(Generic[A, B]):
    """Wadah berisi dua nilai: pertama (tipe A) dan kedua (tipe B)."""

    def __init__(self, pertama: A, kedua: B):
        # [OOP - ENKAPSULASI]: atribut private, hanya bisa dibaca lewat property.
        self.__pertama = pertama
        self.__kedua = kedua

    @property
    def pertama(self) -> A:
        return self.__pertama

    @property
    def kedua(self) -> B:
        return self.__kedua

    def __str__(self) -> str:
        return f"({self.__pertama}, {self.__kedua})"

    def __repr__(self) -> str:
        return f"Pasangan({self.__pertama!r}, {self.__kedua!r})"


# ─────────────────────────────────────────────────────────────
# ↪  O.2  KOLEKSIDATA[T] - KELAS GENERIK SATU PARAMETER TIPE
# ─────────────────────────────────────────────────────────────
# [GENERICS + KOLEKSI - DICT]: wadah generik yang menyimpan objek bertipe T di dalam dict
# (kode -> objek). Dict dipilih karena:
#   - pencarian lewat kode langsung ketemu (hashing), tidak perlu looping dari depan,
#   - kunci dict tidak boleh kembar, sehingga kode ganda bisa ditolak,
#   - dict Python menjaga urutan data dimasukkan (sejak Python 3.7).
# Logika tambah/cari/saring/urutkan ditulis SEKALI, lalu bisa dipakai untuk tipe apa pun:
#   KoleksiData[RingkasanKendaraan], KoleksiData[Rental], KoleksiData[Driver], dst.
# Fungsi ambil_kode menentukan atribut mana yang menjadi kunci, misalnya:
#   KoleksiData(lambda k: k.kode)
class KoleksiData(Generic[T]):
    """Wadah generik: menyimpan objek bertipe T dengan kunci kode yang unik."""

    def __init__(self, ambil_kode: Callable[[T], str]):
        # [KOLEKSI - DICT] + [GENERICS]: label dict[str, T] = kunci teks, nilai bertipe T.
        self.__data: dict[str, T] = {}
        self.__ambil_kode = ambil_kode

    def tambah(self, item: T) -> None:
        # Kode ganda DITOLAK (bukan menimpa diam-diam).
        # Memakai DataConflictError dari bagian A2 (Exception Handling).
        kode = self.__ambil_kode(item)
        if kode in self.__data:
            raise DataConflictError(f'Kode {kode} sudah dipakai.', details={'kode': kode})
        self.__data[kode] = item

    def cari(self, kode: str) -> T:
        # Pencarian langsung lewat kunci dict. KeyError diterjemahkan menjadi
        # EntityNotFoundError agar pesannya jelas bagi pengguna.
        try:
            return self.__data[kode]
        except KeyError as e:
            raise EntityNotFoundError(f'Data dengan kode {kode} tidak ditemukan.') from e

    def semua(self) -> list[T]:
        # Mengembalikan SALINAN berupa list, supaya dict internal tidak bisa diubah dari luar.
        return list(self.__data.values())

    def saring(self, syarat: Callable[[T], bool]) -> list[T]:
        # [KOLEKSI - LAMBDA]: syarat dikirim dari luar, contoh:
        #   koleksi.saring(lambda k: k.jenis == 'Motor')
        return [item for item in self.__data.values() if syarat(item)]

    def urutkan(self, key: Callable[[T], Any] | None = None,
                terbalik: bool = False) -> list[T]:
        # key=None   -> URUTAN ALAMI (memakai __lt__ milik objek T).
        # key=lambda -> URUTAN KHUSUS dari luar, contoh: key=lambda k: k.nama
        return sorted(self.__data.values(), key=key, reverse=terbalik)

    # Method khusus (dunder) agar KoleksiData terasa seperti koleksi bawaan Python.
    def __len__(self) -> int:
        # len(koleksi)
        return len(self.__data)

    def __contains__(self, kode: object) -> bool:
        # 'B 1234 XY' in koleksi
        return kode in self.__data

    def __iter__(self) -> Iterator[T]:
        # for item in koleksi: ...
        return iter(self.__data.values())


# ─────────────────────────────────────────────────────────────
# ↪  O.3  RINGKASANKENDARAAN - KESAMAAN & URUTAN ALAMI OBJEK
# ─────────────────────────────────────────────────────────────
# Ringkasan data kendaraan untuk keperluan laporan (bukan tabel database).
#
# [KOLEKSI - KESAMAAN OBJEK]: dua ringkasan dianggap SAMA jika plat nomornya sama.
#   a is b  -> objek yang sama persis di memori (identitas)
#   a == b  -> dianggap sama menurut __eq__ (plat nomor sama)
# __eq__ WAJIB berpasangan dengan __hash__ yang dihitung dari data yang sama (plat nomor).
# Tanpa __hash__, Python menolak objek masuk set/dict (TypeError: unhashable type).
#
# [KOLEKSI - URUTAN ALAMI]: __lt__ ("kurang dari") = aturan urut baku di DALAM kelas:
#   harga per hari termurah dulu; jika harganya sama, urut plat nomor.
class RingkasanKendaraan:
    """Data ringkas kendaraan dengan aturan kesamaan dan urutan alami."""

    def __init__(self, kode: str, nama: str, jenis: str, harga_per_hari: int):
        self.__kode = kode                 # plat nomor (unik & tidak kosong di tabel vehicle)
        self.__nama = nama
        self.__jenis = jenis
        self.__harga_per_hari = harga_per_hari

    # [OOP - FACTORY METHOD]: membuat ringkasan dari objek Vehicle.
    @classmethod
    def dari_vehicle(cls, vehicle: "Vehicle") -> "RingkasanKendaraan":
        return cls(
            kode=vehicle.vehicle_number,
            nama=vehicle.full_name,
            jenis=vehicle.vehicle_type or '',
            harga_per_hari=int(vehicle.price_per_day or 0),
        )

    @property
    def kode(self) -> str:
        return self.__kode

    @property
    def nama(self) -> str:
        return self.__nama

    @property
    def jenis(self) -> str:
        return self.__jenis

    @property
    def harga_per_hari(self) -> int:
        return self.__harga_per_hari

    def __eq__(self, lain: object) -> bool:
        # Objek dari kelas lain tidak dibandingkan; serahkan ke Python (NotImplemented).
        if not isinstance(lain, RingkasanKendaraan):
            return NotImplemented
        return self.__kode == lain.__kode

    def __hash__(self) -> int:
        # Dihitung dari data yang SAMA dengan __eq__ (plat nomor).
        return hash(self.__kode)

    def __lt__(self, lain: "RingkasanKendaraan") -> bool:
        # Membandingkan tuple: elemen pertama (harga) dulu, jika seri baru elemen kedua (kode).
        return (self.__harga_per_hari, self.__kode) < (lain.__harga_per_hari, lain.__kode)

    def __str__(self) -> str:
        return f"[{self.__kode}] {self.__nama} ({self.__jenis}) - Rp{self.__harga_per_hari:,}".replace(',', '.')

    def __repr__(self) -> str:
        return f"RingkasanKendaraan({self.__kode!r}, {self.__nama!r})"


# ─────────────────────────────────────────────────────────────
# ↪  O.4  LAPORANRENTAL - LAPORAN PENYEWAAN (SEMUA KOLEKSI + GENERICS)
# ─────────────────────────────────────────────────────────────
# Merangkum pesanan yang SAH: sudah Lunas dan tidak Batal
# (aturan yang sama dengan TransactionTotalService, agar angkanya konsisten).
#
# Pemakaian:
#   laporan = LaporanRental.dari_database()
#   laporan.total_pendapatan()
#   laporan.kendaraan_terlaris(3)      -> list[Pasangan[RingkasanKendaraan, int]]
#   laporan.pendapatan_per_jenis()     -> dict[str, int]
#   laporan.jenis_kendaraan()          -> list[str]  (dari set, lalu diurutkan)
#
# Dipakai di: routes.py admin_dashboard() -> tabel "Kendaraan Terlaris" di admin/dashboard.html.
class LaporanRental:
    """Laporan penyewaan dari sekumpulan objek Rental."""

    def __init__(self, daftar_rental: list["Rental"]):
        # [KOLEKSI - LIST COMPREHENSION]: hanya pesanan lunas, tidak batal, dan
        # kendaraannya masih ada yang dimasukkan ke laporan.
        self.__rental_sah: list[Rental] = [
            r for r in daftar_rental
            if r.payment_status == 'Lunas'
            and r.status != Rental.STATUS_BATAL
            and r.vehicle is not None
        ]

    # [OOP - FACTORY METHOD]: membuat laporan langsung dari seluruh data di database.
    @classmethod
    def dari_database(cls) -> "LaporanRental":
        return cls(Rental.query.all())

    def jumlah_pesanan(self) -> int:
        return len(self.__rental_sah)

    def total_pendapatan(self) -> int:
        # sum() + generator: menjumlahkan total harga semua pesanan sah.
        return int(sum(r.total_price for r in self.__rental_sah))

    def jumlah_disewa(self) -> dict[RingkasanKendaraan, int]:
        # [KOLEKSI - DICT PENGHITUNG]: kunci = RingkasanKendaraan, nilai = jumlah disewa.
        # Kunci berupa OBJEK bisa dipakai karena RingkasanKendaraan punya __eq__ + __hash__:
        # dua ringkasan dengan plat sama dianggap kunci yang sama sehingga hitungannya digabung.
        hitung: dict[RingkasanKendaraan, int] = {}
        for r in self.__rental_sah:
            kendaraan = RingkasanKendaraan.dari_vehicle(r.vehicle)
            hitung[kendaraan] = hitung.get(kendaraan, 0) + 1
        return hitung

    def kendaraan_terlaris(self, n: int = 3) -> list[Pasangan[RingkasanKendaraan, int]]:
        # [KOLEKSI - URUTAN KHUSUS DENGAN 2 KRITERIA]:
        #   1. jumlah disewa terbanyak dulu (dibuat negatif agar besar -> kecil),
        #   2. jika seri, nama kendaraan A-Z.
        # Hasilnya dibungkus Pasangan[RingkasanKendaraan, int] (GENERICS).
        urut = sorted(
            self.jumlah_disewa().items(),
            key=lambda kv: (-kv[1], kv[0].nama),
        )
        return [Pasangan(kendaraan, jumlah) for kendaraan, jumlah in urut[:n]]

    def pendapatan_per_jenis(self) -> dict[str, int]:
        # [KOLEKSI - DICT AKUMULATOR]: jenis kendaraan -> total pendapatan.
        total: dict[str, int] = {}
        for r in self.__rental_sah:
            jenis = r.vehicle.vehicle_type or 'Lainnya'
            total[jenis] = total.get(jenis, 0) + int(r.total_price)
        # Dikembalikan urut abjad supaya tampilan selalu konsisten.
        return dict(sorted(total.items()))

    def jenis_kendaraan(self) -> list[str]:
        # [KOLEKSI - SET]: set comprehension membuang jenis yang kembar.
        # Urutan set TIDAK dijamin, jadi diurutkan dulu dengan sorted() sebelum dikembalikan.
        return sorted({r.vehicle.vehicle_type or 'Lainnya' for r in self.__rental_sah})

    def koleksi_kendaraan(self) -> KoleksiData[RingkasanKendaraan]:
        # [GENERICS]: KoleksiData diberi label RingkasanKendaraan; kuncinya plat nomor.
        # Kunci dict jumlah_disewa() sudah unik berkat __eq__/__hash__, lalu sorted() tanpa
        # key memakai URUTAN ALAMI (__lt__): harga termurah dulu, seri -> plat nomor.
        koleksi: KoleksiData[RingkasanKendaraan] = KoleksiData(lambda k: k.kode)
        for kendaraan in sorted(self.jumlah_disewa()):
            koleksi.tambah(kendaraan)
        return koleksi