import React, { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator, Alert, ScrollView } from 'react-native';

// ¡CAMBIA ESTA IP POR LA DE TU COMPUTADORA!
const API_URL = 'http://192.168.3.18:5000/api/registrar';

export default function RegisterScreen() {
  const [form, setForm] = useState({
    nombre_completo: '',
    placa: '',
    matricula: '',
    telefono: '',
    rol: '',
    tipo_vehiculo: 'Carro'
  });
  const [loading, setLoading] = useState(false);

  const handleChange = (name, value) => {
    setForm({ ...form, [name]: value });
  };

  const registrarVehiculo = async () => {
    if (!form.nombre_completo || !form.placa) {
      Alert.alert('Faltan datos', 'El nombre y la placa son campos obligatorios');
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });

      const data = await response.json();
      
      if (data.status === 'success') {
        Alert.alert('Éxito', data.mensaje);
        // Limpiar el formulario después de un registro exitoso
        setForm({ nombre_completo: '', placa: '', matricula: '', telefono: '', rol: '', tipo_vehiculo: 'Carro' });
      } else {
        Alert.alert('Error', data.mensaje);
      }
    } catch (error) {
      Alert.alert('Error de conexión', 'No se pudo conectar al servidor. Revisa tu IP y red.');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Nuevo Registro</Text>
      <Text style={styles.subtitle}>Añade un vehículo autorizado a la base de datos</Text>
      
      <Text style={styles.label}>Nombre Completo *</Text>
      <TextInput 
        style={styles.input} 
        value={form.nombre_completo} 
        onChangeText={(text) => handleChange('nombre_completo', text)} 
        placeholder="Ej. Juan Pérez" 
      />

      <Text style={styles.label}>Placa *</Text>
      <TextInput 
        style={styles.input} 
        value={form.placa} 
        onChangeText={(text) => handleChange('placa', text)} 
        placeholder="Ej. AAA123" 
        autoCapitalize="characters" 
      />

      <Text style={styles.label}>Matrícula / ID (Opcional)</Text>
      <TextInput 
        style={styles.input} 
        value={form.matricula} 
        onChangeText={(text) => handleChange('matricula', text)} 
        placeholder="Ej. ALU-1234" 
      />

      <Text style={styles.label}>Teléfono (Opcional)</Text>
      <TextInput 
        style={styles.input} 
        value={form.telefono} 
        onChangeText={(text) => handleChange('telefono', text)} 
        placeholder="Ej. 5512345678" 
        keyboardType="phone-pad" 
      />

      <Text style={styles.label}>Rol (Opcional)</Text>
      <TextInput 
        style={styles.input} 
        value={form.rol} 
        onChangeText={(text) => handleChange('rol', text)} 
        placeholder="Ej. Alumno, Maestro, Personal..." 
      />

      <TouchableOpacity style={styles.button} onPress={registrarVehiculo} disabled={loading}>
        {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>GUARDAR REGISTRO</Text>}
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flexGrow: 1, padding: 20, backgroundColor: '#f0f2f5' },
  title: { fontSize: 24, fontWeight: 'bold', color: '#004990', marginTop: 10, textAlign: 'center' },
  subtitle: { fontSize: 14, color: '#666', marginBottom: 25, textAlign: 'center' },
  label: { fontSize: 14, fontWeight: 'bold', color: '#333', marginBottom: 5, marginLeft: 5 },
  input: { width: '100%', height: 50, backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 15, fontSize: 16, borderWidth: 1, borderColor: '#ddd', marginBottom: 15 },
  button: { width: '100%', height: 55, backgroundColor: '#009F40', borderRadius: 8, alignItems: 'center', justifyContent: 'center', marginTop: 10, marginBottom: 40 },
  buttonText: { color: '#fff', fontSize: 18, fontWeight: 'bold' }
});