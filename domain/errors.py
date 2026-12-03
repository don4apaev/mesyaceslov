class MesyaceslovError(Exception):
    pass


class ZeroInDate(MesyaceslovError):
    pass


class DateDBError(MesyaceslovError):
    pass


class InitError(MesyaceslovError):
    pass

class UpdateError(MesyaceslovError):
    pass