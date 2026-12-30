export interface User {
  id: string;
  fullName: string;
  studentId: string;
  email: string;
  phone: string;
  vehiclePlate: string;
  userType: string;
  gender: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  fullName: string;
  studentId: string;
  email: string;
  phone: string;
  vehiclePlate: string;
  userType: string;
  gender: string;
  password: string;
}

export interface ProfileUpdatePayload {
  fullName?: string;
  phone?: string;
  vehiclePlate?: string;
}
