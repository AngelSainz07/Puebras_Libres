def Suma():
    Total=0
    print("---Suma---")
    print("Para Terminar La Captura De Numeros Precione 'Enter' o Introduzca 'end'.")
    while True:
        Num=input("Introduzca Un Numero: ").lower().strip()
        if Num=='' or Num=='end':
            print("Captura Finalizada...")
            break
        elif Num=='resta':
            Resta()
        elif Num=='multiplicacion':
            Multiplicacion()
        elif Num=='division':
            Division()
        elif Num=="salir":
            break
        else:
            try:
                Num=float(Num)
                Total=Total+Num
            except ValueError:
                Total=0
                print("Uso De Letras o Simbolos No Permitido...\n Se Borraron Los Datos Ingresados...")
    print("El Total De La Suma Es:",Total)  

def Resta():
    Total=0
    print("---Resta---")
    print("Para Terminar La Captura De Numeros Precione 'Enter' o Introduzca 'end'.")
    while True:
        Num=input("Introduzca Un Numero: ").lower().strip()
        if Num=='' or Num=='end':
            print("Captura Finalizada...")
            break
        elif Num=='suma':
            Suma()
        elif Num=='multiplicacion':
            Multiplicacion()
        elif Num=='division':
            Division()
        elif Num=="salir":
            break
        else:
            try:
                Num=float(Num)
                Total=Total-Num
            except ValueError:
                Total=0
                print("Uso De Letras o Simbolos No Permitido...\n Se Borraron Los Datos Ingresados...")
    print("El Total De La Suma Es:",Total)
    
def Multiplicacion():
    Total=0
    print("---Multiplicacion---")
    print("Para Terminar La Captura De Numeros Precione 'Enter' o Introduzca 'end'.")
    while True:
        Num=input("Introduzca Un Numero: ").lower().strip()
        if Num=='' or Num=='end':
            print("Captura Finalizada...")
            break
        elif Num=='resta':
            Resta()
        elif Num=='suma':
            Suma()
        elif Num=='division':
            Division()
        elif Num=="salir":
            break
        else:
            try:
                Num=float(Num)
                Total=Total*Num
            except ValueError:
                Total=0
                print("Uso De Letras o Simbolos No Permitido...\n Se Borraron Los Datos Ingresados...")
    print("El Total De La Suma Es:",Total)
     
def Division():
    Total=0
    print("---Division---")
    print("Para Terminar La Captura De Numeros Precione 'Enter' o Introduzca 'end'.")
    while True:
        Num=input("Introduzca Un Numero: ").lower().strip()
        if Num=='' or Num=='end':
            print("Captura Finalizada...")
            break
        elif Num=='resta':
            Resta()
        elif Num=='multiplicacion':
            Multiplicacion()
        elif Num=='suma':
            Suma()
        elif Num=="salir":
            break
        else:
            try:
                Num=float(Num)
                Total=Total/Num
            except ValueError:
                Total=0
                print("Uso De Letras o Simbolos No Permitido...\n Se Borraron Los Datos Ingresados...")
            except ZeroDivisionError:
                Total=0
                print("No Es Posible Dividir Entre Cero... ¡ERROR!")
    print("El Total De La Suma Es:",Total)  